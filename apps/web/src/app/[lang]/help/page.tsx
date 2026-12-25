/**
 * Help (#446): common questions by topic, then a form for everything else.
 * The questions are static; only the form waits for the visitor's session, to
 * fill in their name and email.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { AskForm } from "@/components/help/ask-form";
import { OpenLinked } from "@/components/help/open-linked";
import { ArrowForwardIcon, ChevronDownIcon } from "@/components/icons";
import { getHelp, type HelpItem } from "@/content/help";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { getCurrentUser } from "@/lib/session";

export async function generateMetadata({ params }: PageProps<"/[lang]/help">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const { help } = await getDictionary(lang);
  return {
    title: help.title,
    description: help.body,
    alternates: { languages: { ar: "/ar/help", en: "/en/help" } },
  };
}

/** One question; a link to its anchor opens it (<OpenLinked>). */
function Question({ item, locale }: { item: HelpItem; locale: Locale }) {
  return (
    <details
      id={item.id}
      className="group border-stroke bg-surface scroll-mt-24 rounded-2xl border-2"
    >
      <summary className="flex cursor-pointer list-none items-center justify-between gap-4 p-4 font-semibold [&::-webkit-details-marker]:hidden">
        <h3>{item.question}</h3>
        <ChevronDownIcon className="shrink-0 transition-transform group-open:rotate-180 motion-reduce:transition-none" />
      </summary>
      <div className="text-ink-muted flex flex-col items-start gap-3 px-4 pb-4 leading-relaxed">
        {item.answer.map((paragraph) => (
          <p key={paragraph}>{paragraph}</p>
        ))}
        {item.link && (
          <Link
            href={`/${locale}${item.link.href}`}
            className="text-accent inline-flex items-center gap-1.5 font-semibold"
          >
            {item.link.label}
            <ArrowForwardIcon width={16} height={16} />
          </Link>
        )}
      </div>
    </details>
  );
}

/** The form with the visitor's own details, if they are signed in (request-time data). */
async function Ask({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const user = await getCurrentUser();
  return (
    <AskForm
      name={user?.full_name ?? ""}
      // A child's account has no email: they type their guardian's.
      email={user?.email ?? ""}
      locale={locale}
      t={{ help: t.help, errors: t.errors }}
    />
  );
}

export default async function HelpPage({ params }: PageProps<"/[lang]/help">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const h = t.help;
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-14">
      <OpenLinked />
      <h1 className="font-display text-4xl font-extrabold">{h.title}</h1>
      <p className="text-ink-muted mt-2 text-lg">
        {h.body}{" "}
        <a href="#ask" className="text-accent font-semibold underline">
          {h.jump}
        </a>
      </p>

      {getHelp(lang).map((topic) => (
        <section key={topic.id} id={topic.id} className="mt-10 scroll-mt-24">
          <h2 className="font-display text-2xl font-bold">{topic.title}</h2>
          <div className="mt-4 flex flex-col gap-3">
            {topic.items.map((item) => (
              <Question key={item.id} item={item} locale={lang} />
            ))}
          </div>
        </section>
      ))}

      <section
        id="ask"
        className="border-ink bg-surface mt-14 scroll-mt-24 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)] sm:p-10"
      >
        <h2 className="font-display text-2xl font-extrabold">{h.askTitle}</h2>
        <p className="text-ink-muted mt-1 mb-6 text-sm">
          {h.askBody}{" "}
          <Link href={`/${lang}/legal/privacy`} className="text-accent underline">
            {t.settings.privacyLink}
          </Link>
          .
        </p>
        <Suspense fallback={<div className="bg-surface-2 h-64 animate-pulse rounded-2xl" />}>
          <Ask locale={lang} t={t} />
        </Suspense>
      </section>
    </section>
  );
}
