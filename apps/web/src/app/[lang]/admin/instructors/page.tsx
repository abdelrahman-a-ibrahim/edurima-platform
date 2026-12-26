/**
 * Admin: instructors. Decide about applications to teach and invite people
 * (#476), then read what an instructor wrote in both languages, publish it, or
 * take it off the site (#466).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ApplicationDecision } from "@/components/admin/application-decision";
import { InstructorInvitations } from "@/components/admin/instructor-invitations";
import { ProfileDecision } from "@/components/admin/profile-decision";
import { Portrait } from "@/components/instructors/portrait";
import { ProfileBody } from "@/components/instructors/profile-body";
import { buttonClass } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { formatDate, formatNumber, interpolate } from "@/lib/format";
import {
  type AdminApplication,
  listAdminProfiles,
  listApplications,
  listInvitations,
} from "@/lib/instructors";

type Props = PageProps<"/[lang]/admin/instructors">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminInstructors.title };
}

/** Who applied, and their own words. */
function Application({
  x,
  locale,
  a,
}: {
  x: AdminApplication;
  locale: Locale;
  a: Dictionary["adminInstructors"];
}) {
  const day = (value: string) => formatDate(value, locale, "Africa/Cairo");
  return (
    <>
      <div>
        <p className="font-display text-lg font-bold">
          <Link href={`/${locale}/admin/people/${x.user_id}`} className="underline">
            <bdi>{x.full_name}</bdi>
          </Link>
        </p>
        <p className="text-ink-muted text-sm break-all">
          <bdi dir="ltr">{x.email}</bdi>
        </p>
        <p className="text-ink-muted text-sm">
          {interpolate(a.sentOn, { date: day(x.created_at) })}
        </p>
      </div>
      <dl className="flex flex-col gap-3 text-sm">
        <div>
          <dt className="text-ink-muted">{a.wants}</dt>
          <dd className="text-base font-semibold break-words" dir="auto">
            {x.topic}
          </dd>
        </div>
        <div>
          <dt className="text-ink-muted">{a.aboutThem}</dt>
          <dd className="break-words whitespace-pre-line" dir="auto">
            {x.about}
          </dd>
        </div>
        {x.link && (
          <div>
            <dt className="text-ink-muted">{a.theirLink}</dt>
            <dd>
              {/* Written by a stranger: it opens apart from the admin page. */}
              <a
                href={x.link}
                target="_blank"
                rel="noopener noreferrer nofollow"
                dir="ltr"
                className="text-accent break-all underline"
              >
                {x.link}
              </a>
            </dd>
          </div>
        )}
      </dl>
      {x.status !== "waiting" && (
        <div className="text-sm">
          <p className="font-semibold">
            {interpolate(x.status === "approved" ? a.decidedApproved : a.decidedRejected, {
              date: day(x.decided_at!),
            })}
          </p>
          {x.reason && (
            <p className="mt-1 break-words whitespace-pre-line" dir="auto">
              {x.reason}
            </p>
          )}
        </div>
      )}
    </>
  );
}

/** Applications to teach (request-time data). */
async function Applications({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listApplications()]);
  const a = t.adminInstructors;
  if (!result.ok) return <p className="text-ink-muted mt-4">{a.applicationsUnavailable}</p>;
  const waiting = result.data.filter((x) => x.status === "waiting");
  const decided = result.data.filter((x) => x.status !== "waiting");
  const card = "border-stroke bg-surface flex min-w-0 flex-col gap-4 rounded-2xl border-2 p-5";
  return (
    <div className="mt-4 flex flex-col gap-4">
      {waiting.length === 0 ? (
        <p className="border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6 text-center">
          {a.noApplications}
        </p>
      ) : (
        <ul className="flex flex-col gap-4">
          {waiting.map((x) => (
            <li key={x.id} className={card}>
              <Application x={x} locale={locale} a={a} />
              <ApplicationDecision
                application={{ id: x.id, full_name: x.full_name }}
                t={{ adminInstructors: a, errors: t.errors }}
              />
            </li>
          ))}
        </ul>
      )}
      {decided.length > 0 && (
        <details>
          <summary className="w-fit cursor-pointer font-semibold">
            {interpolate(a.decidedTitle, { n: formatNumber(decided.length, locale) })}
          </summary>
          <ul className="mt-3 flex flex-col gap-4">
            {decided.map((x) => (
              <li key={x.id} className={card}>
                <Application x={x} locale={locale} a={a} />
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/** The form to invite, and who was invited (request-time data). */
async function Invitations({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listInvitations()]);
  const a = t.adminInstructors;
  if (!result.ok) return <p className="text-ink-muted mt-4">{a.invitationsUnavailable}</p>;
  return (
    <InstructorInvitations
      invitations={result.data}
      locale={locale}
      t={{ adminInstructors: a, errors: t.errors }}
    />
  );
}

/** Every profile, those that wait first (request-time data). */
async function Profiles({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listAdminProfiles()]);
  const a = t.adminInstructors;
  if (!result.ok) return <p className="text-ink-muted mt-8">{a.unavailable}</p>;
  if (result.data.length === 0) {
    return (
      <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
        {a.empty}
      </p>
    );
  }
  return (
    <ul className="mt-6 flex flex-col gap-4">
      {result.data.map((x) => (
        <li
          key={x.id}
          className="border-stroke bg-surface flex min-w-0 flex-col gap-5 rounded-2xl border-2 p-5"
        >
          <div className="flex flex-wrap items-center gap-4">
            <Portrait url={x.photo_url} name={x.text.name_en} className="size-20 text-3xl" />
            <div className="flex min-w-0 flex-1 basis-48 flex-col gap-1">
              <p className="font-semibold">
                {x.published
                  ? x.waiting
                    ? a.changed
                    : a.published
                  : x.waiting
                    ? a.waiting
                    : a.hidden}
              </p>
              <p className="text-ink-muted text-sm">
                {a.account}{" "}
                <Link href={`/${locale}/admin/people/${x.user_id}`} className="underline">
                  <bdi>{x.account_name}</bdi>
                </Link>
              </p>
              {x.published && (
                <Link
                  href={`/${locale}/instructors/${x.slug}`}
                  className="text-accent text-sm font-semibold"
                >
                  {t.instructors.see}
                </Link>
              )}
            </div>
          </div>
          {/* Both languages: visitors of each read only theirs. */}
          <div className="grid gap-6 lg:grid-cols-2">
            {(["en", "ar"] as const).map((l) => (
              <div
                key={l}
                lang={l}
                dir={l === "ar" ? "rtl" : "ltr"}
                className="flex min-w-0 flex-col gap-3"
              >
                <h3 className="font-display text-xl font-bold">{x.text[`name_${l}`]}</h3>
                <p className="text-ink-muted">{x.text[`headline_${l}`]}</p>
                <ProfileBody text={x.text} locale={l} t={t.instructors} />
              </div>
            ))}
          </div>
          {(x.photo_status === "processing" || x.photo_status === "rejected") && (
            <p className="text-sm font-semibold">
              {x.photo_status === "processing" ? a.photoChecking : a.photoRejected}
            </p>
          )}
          <ProfileDecision profile={x} t={{ adminInstructors: a, errors: t.errors }} />
        </li>
      ))}
    </ul>
  );
}

export default async function AdminInstructorsPage({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const a = t.adminInstructors;
  const loading = <div className="bg-surface-2 mt-4 h-40 animate-pulse rounded-2xl" />;
  // One part per question of the admin: who asks, whom do I ask, what do visitors see.
  const parts = [
    {
      id: "applications",
      title: a.applicationsTitle,
      body: interpolate(a.applicationsBody, { page: t.teach.title }),
      content: <Applications locale={lang} />,
    },
    {
      id: "invitations",
      title: a.invitationsTitle,
      body: a.invitationsBody,
      content: <Invitations locale={lang} />,
    },
    {
      id: "profiles",
      title: a.profilesTitle,
      body: a.profilesBody,
      content: <Profiles locale={lang} />,
    },
  ];
  return (
    <>
      <h1 className="font-display text-3xl font-extrabold">{a.title}</h1>
      <p className="text-ink-muted mt-2 max-w-2xl">{a.body}</p>
      <nav aria-label={a.jump} className="mt-5 flex flex-wrap gap-2">
        {parts.map((part) => (
          <a key={part.id} href={`#${part.id}`} className={buttonClass("pill")}>
            {part.title}
          </a>
        ))}
      </nav>
      {parts.map((part) => (
        <section key={part.id} id={part.id} className="mt-10 scroll-mt-24">
          <h2 className="font-display text-2xl font-extrabold">{part.title}</h2>
          <p className="text-ink-muted mt-1 max-w-2xl">{part.body}</p>
          <Suspense fallback={loading}>{part.content}</Suspense>
        </section>
      ))}
    </>
  );
}
