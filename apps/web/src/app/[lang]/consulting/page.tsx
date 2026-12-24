/**
 * For teams (#32): what we do for companies (consultations, infrastructure
 * reviews, private training) and the form to ask for it. No account needed.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { RequestForm } from "@/components/consulting/request-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/consulting">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.consulting.title, description: t.consulting.body };
}

/** The three services, in the order of the form's list. */
const SERVICES = [
  { key: "consultation", tone: "bg-accent" },
  { key: "infra_review", tone: "bg-teal" },
  { key: "team_training", tone: "bg-sun" },
] as const;

export default async function Page({ params }: PageProps<"/[lang]/consulting">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const c = t.consulting;
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-14">
      <h1 className="font-display text-4xl font-extrabold">{c.title}</h1>
      <p className="text-ink-muted mt-2 max-w-2xl">{c.body}</p>

      <ul className="mt-8 grid gap-4 md:grid-cols-3">
        {SERVICES.map(({ key, tone }) => (
          <li
            key={key}
            className="border-ink bg-surface flex flex-col gap-3 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)]"
          >
            <span className={`border-ink size-9 rounded-lg border-2 ${tone}`} aria-hidden="true" />
            <h2 className="font-display text-lg font-bold">{c.kinds[key]}</h2>
            <p className="text-ink-muted text-sm">{c.about[key]}</p>
          </li>
        ))}
      </ul>

      <div className="border-ink bg-surface mt-10 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)] sm:p-10">
        <h2 className="font-display text-2xl font-extrabold">{c.formTitle}</h2>
        <p className="text-ink-muted mt-1 mb-6 text-sm">
          {c.formBody}{" "}
          <Link href={`/${lang}/legal/privacy`} className="text-accent underline">
            {t.settings.privacyLink}
          </Link>
        </p>
        {/* Only the strings the form needs are sent to the browser. */}
        <RequestForm
          locale={lang}
          t={{
            consulting: c,
            errors: t.errors,
            auth: { required: t.auth.required, invalidEmail: t.auth.invalidEmail },
          }}
        />
      </div>
    </section>
  );
}
