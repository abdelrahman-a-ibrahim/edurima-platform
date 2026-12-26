/**
 * Admin: profiles of instructors (#466). Read what an instructor wrote in both
 * languages, publish it, or take it off the site.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ProfileDecision } from "@/components/admin/profile-decision";
import { Portrait } from "@/components/instructors/portrait";
import { ProfileBody } from "@/components/instructors/profile-body";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listAdminProfiles } from "@/lib/instructors";

type Props = PageProps<"/[lang]/admin/instructors">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminInstructors.title };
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
                <h2 className="font-display text-xl font-bold">{x.text[`name_${l}`]}</h2>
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
  const a = (await getDictionary(lang)).adminInstructors;
  return (
    <>
      <h1 className="font-display text-3xl font-extrabold">{a.title}</h1>
      <p className="text-ink-muted mt-2 max-w-2xl">{a.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-6 h-64 animate-pulse rounded-2xl" />}>
        <Profiles locale={lang} />
      </Suspense>
    </>
  );
}
