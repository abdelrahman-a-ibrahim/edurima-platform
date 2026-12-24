/**
 * For organisations (#380): the visitor says who they are, and each page shows
 * the solutions for them before the contact form.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ArrowForwardIcon, CheckIcon } from "@/components/icons";
import { Steps } from "@/components/institutions/steps";
import { AUDIENCES } from "@/config/institutions";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/institutions">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const i = (await getDictionary(lang)).institutions;
  return {
    title: i.title,
    description: i.metaBody,
    alternates: { languages: { ar: "/ar/institutions", en: "/en/institutions" } },
    openGraph: { title: i.title, description: i.metaBody, type: "website" },
  };
}

export default async function InstitutionsPage({ params }: PageProps<"/[lang]/institutions">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const i = t.institutions;
  return (
    <>
      <section className="relative overflow-hidden">
        <div className="bg-blueprint pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="relative mx-auto w-full max-w-6xl px-4 py-14">
          <p className="text-teal-ink font-semibold">{i.title}</p>
          <h1 className="font-display mt-2 max-w-3xl text-4xl font-extrabold sm:text-5xl">
            {i.heroTitle}
          </h1>
          <p className="text-ink-muted mt-4 max-w-2xl text-lg">{i.heroBody}</p>

          <h2 className="font-display mt-10 text-2xl font-extrabold">{i.chooseTitle}</h2>
          <ul className="mt-5 grid gap-5 md:grid-cols-3">
            {AUDIENCES.map((audience) => {
              const a = i.audiences[audience.slug];
              return (
                <li key={audience.slug} className="flex">
                  <Link
                    href={`/${lang}/institutions/${audience.slug}`}
                    className="group border-ink bg-surface flex flex-1 flex-col gap-3 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]"
                  >
                    <span
                      className={cn("border-ink size-10 rounded-lg border-2", audience.tone)}
                      aria-hidden="true"
                    />
                    <span className="font-display text-xl font-bold">{a.name}</span>
                    <span className="text-ink-muted text-sm">{a.card}</span>
                    {/* The services by name, so nobody has to open three pages to compare. */}
                    <span className="flex flex-col gap-1.5 text-sm">
                      {audience.services.map((service) => (
                        <span key={service} className="flex items-start gap-2">
                          <CheckIcon className="text-teal-ink mt-0.5 shrink-0" />
                          {t.consulting.kinds[service]}
                        </span>
                      ))}
                    </span>
                    <span className="text-accent mt-auto inline-flex items-center gap-1 pt-2 text-sm font-semibold">
                      {i.open}
                      <ArrowForwardIcon />
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      </section>
      <Steps locale={lang} t={i} />
    </>
  );
}
