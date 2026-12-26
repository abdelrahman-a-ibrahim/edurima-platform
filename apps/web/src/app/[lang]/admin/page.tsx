/**
 * Admin overview (#112, #219): a friendly card per section with its icon, a
 * live number (payments waiting, published courses, open groups, active
 * coupons) and a link. Numbers load inside <Suspense>; if the API is slow
 * the cards show without them.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { SectionIcon } from "@/components/admin/section-icon";
import { ADMIN_SECTIONS, type AdminSection } from "@/components/admin/sections";
import { ArrowForwardIcon } from "@/components/icons";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import {
  getTeamInbox,
  getTransferSettings,
  listCaptureReviews,
  listCohorts,
  listCommunityReports,
  listCoupons,
  listFailedEmails,
  listCourses,
  listLeads,
  listOrders,
  listOrganisations,
  listSeries,
} from "@/lib/admin";
import { formatNumber, interpolate } from "@/lib/format";
import { listAdminProfiles, listApplications } from "@/lib/instructors";
import { listAdminReviews } from "@/lib/reviews";

export async function generateMetadata({ params }: PageProps<"/[lang]/admin">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).admin.title };
}

/** One line of live status per section (null when unknown). */
async function stats(locale: Locale, t: Dictionary): Promise<Record<string, string | null>> {
  await connection();
  const [
    orders,
    courses,
    cohorts,
    coupons,
    leads,
    series,
    captures,
    reports,
    organisations,
    reviews,
    profiles,
    applications,
    failed,
  ] = await Promise.all([
    listOrders("pending"),
    listCourses(),
    listCohorts(),
    listCoupons(),
    listLeads({ status: "new", limit: 100 }),
    listSeries(),
    // Its card shows once the apps exist (#169).
    isAvailable("apps") ? listCaptureReviews() : null,
    listCommunityReports(),
    listOrganisations({ limit: 200 }),
    listAdminReviews("waiting"),
    listAdminProfiles(),
    listApplications(),
    listFailedEmails(),
  ]);
  const n = (count: number) => formatNumber(count, locale);
  return {
    // The list is capped at 100 rows, so 100 means "100 or more".
    orders: orders.ok
      ? interpolate(t.admin.ordersStat, {
          n: orders.data.length >= 100 ? `${n(100)}+` : n(orders.data.length),
        })
      : null,
    courses: courses.ok
      ? interpolate(t.admin.coursesStat, {
          n: n(courses.data.filter((c) => c.status === "published").length),
        })
      : null,
    cohorts: cohorts.ok
      ? interpolate(t.admin.cohortsStat, {
          n: n(cohorts.data.filter((c) => c.status === "open").length),
        })
      : null,
    enrollments: t.admin.enrollmentsStat,
    people: t.admin.peopleStat,
    coupons: coupons.ok
      ? interpolate(t.admin.couponsStat, { n: n(coupons.data.filter((c) => c.is_active).length) })
      : null,
    leads: leads.ok
      ? interpolate(t.admin.leadsStat, {
          n: leads.data.length >= 100 ? `${n(100)}+` : n(leads.data.length),
        })
      : null,
    series: series.ok
      ? interpolate(t.admin.seriesStat, { n: n(series.data.filter((s) => s.on_sale).length) })
      : null,
    protection: captures?.ok
      ? interpolate(t.admin.protectionStat, { n: n(captures.data.length) })
      : null,
    community: reports.ok
      ? interpolate(t.admin.communityStat, { n: n(reports.data.length) })
      : null,
    young: t.admin.youngStat,
    points: t.admin.pointsStat,
    organisations: organisations.ok
      ? interpolate(t.admin.organisationsStat, {
          n: n(organisations.data.reduce((sum, o) => sum + o.running, 0)),
        })
      : null,
    // The list is capped at 50 rows.
    reviews: reviews.ok
      ? interpolate(t.admin.reviewsStat, {
          n: reviews.data.length >= 50 ? `${n(50)}+` : n(reviews.data.length),
        })
      : null,
    // Applications to decide about, and profiles to publish.
    instructors:
      profiles.ok && applications.ok
        ? interpolate(t.admin.reviewsStat, {
            n: n(
              profiles.data.filter((x) => x.waiting).length +
                applications.data.filter((x) => x.status === "waiting").length,
            ),
          })
        : null,
    // The list is capped at 100 rows.
    emails: failed.ok
      ? interpolate(t.admin.emailsStat, {
          n: failed.data.length >= 100 ? `${n(100)}+` : n(failed.data.length),
        })
      : null,
    audit: t.admin.auditStat,
  };
}

/** The cards (shared by the live version and the loading fallback). */
function Cards({
  locale,
  t,
  numbers,
}: {
  locale: Locale;
  t: Dictionary;
  numbers: Record<string, string | null>;
}) {
  return (
    <div className="mt-8 grid gap-4 sm:grid-cols-2">
      {ADMIN_SECTIONS.filter((s) => s.ready).map((s: AdminSection) => (
        <Link
          key={s.path}
          href={`/${locale}/admin${s.path}`}
          className="group border-stroke bg-surface hover:border-ink flex flex-col gap-3 rounded-2xl border-2 p-5 transition hover:-translate-y-0.5 hover:shadow-[var(--shadow-chunky-sm)]"
        >
          <div className="flex items-center gap-3">
            <SectionIcon section={s} />
            <h2 className="font-display text-xl font-bold">{t.admin[s.label]}</h2>
          </div>
          <p className="text-ink-muted text-sm">{t.admin[s.body]}</p>
          <div className="mt-auto flex items-center justify-between gap-2 pt-1">
            {/* Live number, e.g. "Waiting for confirmation: 3". */}
            <span className="bg-surface-2 rounded-full px-3 py-1 text-xs font-semibold">
              {numbers[s.icon] ?? "…"}
            </span>
            <span className="text-accent inline-flex items-center gap-1 text-sm font-semibold">
              {t.admin.open}
              <ArrowForwardIcon className="transition group-hover:translate-x-0.5 rtl:group-hover:-translate-x-0.5" />
            </span>
          </div>
        </Link>
      ))}
    </div>
  );
}

/** Cards with their numbers (request-time data). */
async function LiveCards({ locale, t }: { locale: Locale; t: Dictionary }) {
  const [numbers, inbox, transfers] = await Promise.all([
    stats(locale, t),
    getTeamInbox(),
    getTransferSettings(),
  ]);
  const missing = inbox.ok && !inbox.data.email;
  const noAddress = transfers.ok && !transfers.data.address;
  const settings =
    inbox.ok && transfers.ok
      ? missing || noAddress
        ? t.admin.settingsUnset
        : t.admin.settingsSet
      : null;
  const warnings = [
    // Nobody can pay by InstaPay before this is set (#484).
    noAddress && t.admin.transfersMissing,
    // Payments wait unnoticed while the team has no address (#474).
    missing && t.admin.inboxMissing,
  ].filter((text) => text !== false);
  return (
    <>
      {warnings.map((text) => (
        <p key={text} className="border-sun bg-surface mt-6 rounded-2xl border-2 p-4 text-sm">
          {text}{" "}
          <Link href={`/${locale}/admin/settings`} className="text-accent font-semibold underline">
            {t.admin.inboxMissingLink}
          </Link>
        </p>
      ))}
      <Cards locale={locale} t={t} numbers={{ ...numbers, settings }} />
    </>
  );
}

export default async function AdminHome({ params }: PageProps<"/[lang]/admin">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.admin.overviewTitle}</h1>
      <p className="text-ink-muted mt-1">{t.admin.overviewBody}</p>
      <Suspense fallback={<Cards locale={lang} t={t} numbers={{}} />}>
        <LiveCards locale={lang} t={t} />
      </Suspense>
    </div>
  );
}
