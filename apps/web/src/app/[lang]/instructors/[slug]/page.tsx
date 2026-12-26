/** The public page of one instructor (#466): who they are and what they teach now. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { Portrait } from "@/components/instructors/portrait";
import { ProfileBody } from "@/components/instructors/profile-body";
import { JsonLd } from "@/components/json-ld";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatDate, interpolate } from "@/lib/format";
import { getInstructor } from "@/lib/instructors";
import { pageMetadata } from "@/lib/page-info";
import { siteUrl } from "@/lib/runtime-config";
import { person } from "@/lib/structured-data";

type Props = PageProps<"/[lang]/instructors/[slug]">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, slug } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata(`/instructors/${slug}`, lang);
}

/** The page body (request-time data). */
async function Profile({ params }: Props) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang)) notFound();
  const [t, result] = await Promise.all([getDictionary(lang), getInstructor(slug)]);
  if (!result.ok && result.reason === "missing") notFound();
  const i = t.instructors;
  if (!result.ok) return <p className="text-ink-muted">{i.unavailable}</p>;
  const x = result.data;
  const ar = lang === "ar";
  const name = ar ? x.name_ar : x.name_en;
  return (
    <article className="flex flex-col gap-8">
      <JsonLd data={person({ site: siteUrl(), path: `/instructors/${x.slug}`, locale: lang }, x)} />
      <header className="flex flex-wrap items-center gap-6">
        <Portrait url={x.photo_url} name={name} className="size-32 text-5xl sm:size-40" />
        <div className="flex min-w-0 flex-1 basis-60 flex-col gap-2">
          <p className="text-ink-muted text-sm font-semibold">{i.one}</p>
          <h1 className="font-display text-4xl font-extrabold">{name}</h1>
          <p className="text-ink-muted text-lg">{ar ? x.headline_ar : x.headline_en}</p>
        </div>
      </header>
      <ProfileBody text={x} locale={lang} t={i} />
      {x.groups.length > 0 && (
        <section>
          <h2 className="font-display text-2xl font-bold">{i.teaches}</h2>
          <ul className="mt-4 grid gap-3 sm:grid-cols-2">
            {x.groups.map((g) => (
              <li key={g.slug}>
                <Link
                  href={`/${lang}/courses/live/${g.slug}`}
                  className="border-stroke bg-surface hover:border-ink block h-full rounded-2xl border-2 p-5"
                >
                  <span className="font-display block text-lg font-bold">
                    {ar ? g.course_title_ar : g.course_title_en}
                  </span>
                  <span className="text-ink-muted block text-sm">
                    {interpolate(t.teaching.startsOn, {
                      date: formatDate(g.starts_on, lang, "UTC"),
                    })}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}

export default function InstructorPage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Profile {...props} />
      </Suspense>
    </section>
  );
}
