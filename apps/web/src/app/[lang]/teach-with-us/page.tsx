/**
 * Teach at Edurima (#476, #482): how it works, and the form to apply. For
 * visitors: it needs no account, and nothing links here after a login.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { Steps } from "@/components/institutions/steps";
import { ApplicationForm } from "@/components/teach/application-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { pageMetadata } from "@/lib/page-info";

type Props = PageProps<"/[lang]/teach-with-us">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata("/teach-with-us", lang);
}

export default async function TeachWithUsPage({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const x = t.teach;
  return (
    <>
      <section className="relative overflow-hidden">
        <div className="bg-blueprint pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="relative mx-auto grid w-full max-w-6xl gap-10 px-4 py-14 lg:grid-cols-2">
          <div>
            <p className="text-teal-ink font-semibold">{x.title}</p>
            <h1 className="font-display mt-2 text-4xl font-extrabold sm:text-5xl">{x.heroTitle}</h1>
            <p className="text-ink-muted mt-4 max-w-xl text-lg">{x.heroBody}</p>
          </div>
          <div className="border-ink bg-surface min-w-0 self-start rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]">
            <h2 className="font-display mb-4 text-2xl font-extrabold">{x.formTitle}</h2>
            <ApplicationForm locale={lang} t={{ teach: x, errors: t.errors }} />
          </div>
        </div>
      </section>
      <Steps locale={lang} t={x} />
    </>
  );
}
