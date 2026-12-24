/**
 * Solutions for schools, universities or companies (#380): what we do for them,
 * how we work, common questions, and only then the form. No account needed.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CheckIcon } from "@/components/icons";
import { RequestForm } from "@/components/institutions/request-form";
import { Steps } from "@/components/institutions/steps";
import { ButtonLink } from "@/components/ui/button";
import { type Audience, audienceOf } from "@/config/institutions";
import { isLocale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";

type Props = PageProps<"/[lang]/institutions/[audience]">;
type Solution = { title: string; body: string; points: string[] };
type Question = { q: string; a: string; link?: boolean };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, audience: slug } = await params;
  const audience = audienceOf(slug);
  if (!isLocale(lang) || !audience) return {};
  const a = (await getDictionary(lang)).institutions.audiences[audience.slug];
  const path = `institutions/${audience.slug}`;
  return {
    title: a.title,
    description: a.body,
    alternates: { languages: { ar: `/ar/${path}`, en: `/en/${path}` } },
    openGraph: { title: a.title, description: a.body, type: "website" },
  };
}

/** The solutions in the order of the form's list. */
function solutionsOf(audience: Audience, t: Dictionary): [string, Solution][] {
  const texts: Record<string, Solution> = t.institutions.audiences[audience.slug].solutions;
  return audience.services.map((service) => [service, texts[service]!]);
}

export default async function AudiencePage({ params }: Props) {
  const { lang, audience: slug } = await params;
  const audience = audienceOf(slug);
  if (!isLocale(lang) || !audience) notFound();
  const t = await getDictionary(lang);
  const i = t.institutions;
  const a = i.audiences[audience.slug];
  const questions: Question[] = a.questions;
  return (
    <>
      <section className="mx-auto w-full max-w-6xl px-4 py-14">
        <Link href={`/${lang}/institutions`} className="text-ink-muted underline">
          {i.back}
        </Link>
        <p className="text-teal-ink mt-4 font-semibold">{a.name}</p>
        <h1 className="font-display mt-2 max-w-3xl text-4xl font-extrabold sm:text-5xl">
          {a.title}
        </h1>
        <p className="text-ink-muted mt-4 max-w-2xl text-lg">{a.body}</p>

        <h2 className="font-display mt-12 text-3xl font-extrabold">{i.solutionsTitle}</h2>
        <ul
          className={cn(
            "mt-6 grid gap-5 md:grid-cols-2",
            audience.services.length === 3 && "lg:grid-cols-3",
          )}
        >
          {solutionsOf(audience, t).map(([service, solution]) => (
            <li
              key={service}
              className="border-ink bg-surface flex flex-col gap-3 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)]"
            >
              <span
                className={cn("border-ink size-9 rounded-lg border-2", audience.tone)}
                aria-hidden="true"
              />
              <h3 className="font-display text-xl font-bold">{solution.title}</h3>
              <p className="text-ink-muted">{solution.body}</p>
              <ul className="flex flex-col gap-2">
                {solution.points.map((point) => (
                  <li key={point} className="flex items-start gap-2">
                    <CheckIcon className="text-teal-ink mt-1 shrink-0" />
                    {point}
                  </li>
                ))}
              </ul>
              {/* A school can judge the work before it writes to us (#385). */}
              {audience.slug === "schools" && service === "curriculum" && (
                <Link
                  href={`/${lang}/institutions/curriculum`}
                  className="text-accent mt-auto font-semibold underline"
                >
                  {i.seeSample}
                </Link>
              )}
            </li>
          ))}
        </ul>
        <ButtonLink href="#contact" className="mt-8">
          {i.contact}
        </ButtonLink>
      </section>

      <Steps locale={lang} t={i} />

      <section className="mx-auto w-full max-w-3xl px-4 py-14">
        <h2 className="font-display text-3xl font-extrabold">{i.questionsTitle}</h2>
        <dl className="mt-6 flex flex-col gap-6">
          {questions.map((item) => (
            <div key={item.q} className="border-stroke border-b-2 pb-6 last:border-0">
              <dt className="font-display text-lg font-bold">{item.q}</dt>
              <dd className="text-ink-muted mt-1">
                {item.a}{" "}
                {item.link && (
                  <Link href={`/${lang}/legal/young`} className="text-accent underline">
                    {t.nextgen.safetyLink}
                  </Link>
                )}
              </dd>
            </div>
          ))}
        </dl>

        <div
          id="contact"
          className="border-ink bg-surface mt-6 scroll-mt-24 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)] sm:p-10"
        >
          <h2 className="font-display text-2xl font-extrabold">{i.formTitle}</h2>
          <p className="text-ink-muted mt-1 mb-6 text-sm">
            {t.consulting.formBody}{" "}
            <Link href={`/${lang}/legal/privacy`} className="text-accent underline">
              {t.settings.privacyLink}
            </Link>
          </p>
          {/* Only the strings the form needs are sent to the browser. */}
          <RequestForm
            audience={audience.slug}
            locale={lang}
            t={{
              consulting: t.consulting,
              errors: t.errors,
              auth: { required: t.auth.required, invalidEmail: t.auth.invalidEmail },
            }}
          />
        </div>
      </section>
    </>
  );
}
