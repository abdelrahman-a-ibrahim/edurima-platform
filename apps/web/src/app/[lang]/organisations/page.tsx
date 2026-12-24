/** Where the visitor manages or teaches (#382); with one organisation, straight to it. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { getMyOrganisations } from "@/lib/organisations";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/organisations">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).organisation.listTitle, robots: { index: false } };
}

/** The list (request-time data). */
async function Organisations({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  await requireUser(locale, `/${locale}/organisations`);
  const mine = await getMyOrganisations();
  const o = t.organisation;
  const note = "border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6";
  if (!mine.ok) return <p className={note}>{o.unavailable}</p>;
  if (mine.data.length === 0) return <p className={note}>{o.none}</p>;
  if (mine.data.length === 1) redirect(`/${locale}/organisations/${mine.data[0]!.id}`);
  return (
    <ul className="flex flex-col gap-3">
      {mine.data.map((x) => (
        <li key={x.id}>
          <Link
            href={`/${locale}/organisations/${x.id}`}
            className="border-stroke bg-surface hover:border-ink block rounded-2xl border-2 p-5"
          >
            <span className="font-display text-lg font-bold">
              <bdi>{x.name}</bdi>
            </span>
            <span className="text-ink-muted block text-sm">
              {x.manager ? o.manageBody : o.teachBody}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export default async function OrganisationsPage({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="font-display mb-8 text-4xl font-extrabold">{t.organisation.listTitle}</h1>
      <Suspense fallback={<div className="bg-surface-2 h-48 animate-pulse rounded-3xl" />}>
        <Organisations locale={lang} t={t} />
      </Suspense>
    </section>
  );
}
