/**
 * How we write a curriculum with a school, and a real sample of one (#385): a
 * plan for each grade and one complete lesson. A school can judge our work here
 * before it talks to us. Static: the content is in `src/content/curriculum`.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CheckIcon } from "@/components/icons";
import { ButtonLink } from "@/components/ui/button";
import { type Curriculum, type Grade, getCurriculum } from "@/content/curriculum";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { formatMinutes, formatNumber, interpolate } from "@/lib/format";

type Props = PageProps<"/[lang]/institutions/curriculum">;
type Text = Dictionary["curriculum"];

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = (await getDictionary(lang)).curriculum;
  const path = "institutions/curriculum";
  return {
    title: t.title,
    description: t.body,
    alternates: { languages: { ar: `/ar/${path}`, en: `/en/${path}` } },
    openGraph: { title: t.title, description: t.body, type: "website" },
  };
}

/** Points with a check mark. */
function Points({ items }: { items: string[] }) {
  return (
    <ul className="flex flex-col gap-2">
      {items.map((item) => (
        <li key={item} className="flex items-start gap-2">
          <CheckIcon className="text-teal-ink mt-1 shrink-0" />
          {item}
        </li>
      ))}
    </ul>
  );
}

/** One grade, closed until it is chosen: nine open plans would be a wall of text. */
function GradePlan({ grade, locale, t }: { grade: Grade; locale: Locale; t: Text }) {
  const count = (n: number) => interpolate(t.sessions, { n: formatNumber(n, locale) });
  // "13–14" with the digits of the language, like the other numbers.
  const ages = grade.ages.replace(/\d+/g, (n) => formatNumber(Number(n), locale));
  return (
    <details
      id={grade.id}
      className="border-ink bg-surface group rounded-2xl border-2 shadow-[var(--shadow-chunky-sm)]"
    >
      <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-x-6 gap-y-1 p-5">
        <span>
          <span className="text-ink-muted block text-sm">
            {grade.grade} · {interpolate(t.ages, { ages })}
          </span>
          <span className="font-display text-xl font-bold">{grade.title}</span>
        </span>
        <span className="text-accent text-sm font-semibold underline">
          <span className="group-open:hidden">{t.show}</span>
          <span className="hidden group-open:inline">{t.hide}</span>
        </span>
      </summary>
      <div className="border-stroke grid gap-6 border-t-2 p-5 md:grid-cols-[3fr_2fr]">
        <div>
          <h4 className="font-semibold">
            {t.units} · {count(grade.sessions)}
          </h4>
          <ol className="mt-3 flex flex-col gap-3">
            {grade.units.map((unit) => (
              <li key={unit.title} className="border-stroke rounded-xl border-2 p-3">
                <p className="flex flex-wrap justify-between gap-2 font-semibold">
                  {unit.title}
                  <span className="text-ink-muted text-sm font-normal">{count(unit.sessions)}</span>
                </p>
                <p className="text-ink-muted mt-1 text-sm">{unit.body}</p>
              </li>
            ))}
          </ol>
        </div>
        <div className="flex flex-col gap-5">
          <div>
            <h4 className="mb-3 font-semibold">{t.outcomes}</h4>
            <Points items={grade.outcomes} />
          </div>
          <div className="bg-sun/20 border-sun rounded-xl border-2 p-4">
            <h4 className="font-semibold">{t.project}</h4>
            <p className="mt-1">{grade.project}</p>
          </div>
        </div>
      </div>
    </details>
  );
}

/** A complete lesson, the way a teacher gets it. */
function Lesson({ lesson, locale, t }: { lesson: Curriculum["lesson"]; locale: Locale; t: Text }) {
  const minutes = (n: number) => formatMinutes(n, locale);
  return (
    <article className="border-ink bg-surface mt-6 flex flex-col gap-7 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)] sm:p-10">
      <header>
        <p className="text-ink-muted text-sm">
          {lesson.grade} · {lesson.unit} · {minutes(lesson.minutes)}
        </p>
        <h3 className="font-display mt-1 text-2xl font-extrabold">{lesson.title}</h3>
        <p className="mt-3">
          <strong>{t.goal}</strong> {lesson.goal}
        </p>
      </header>
      <section>
        <h4 className="mb-3 font-semibold">{t.before}</h4>
        <Points items={lesson.before} />
      </section>
      <section>
        <h4 className="font-semibold">{t.plan}</h4>
        <ol className="mt-3 flex flex-col gap-3">
          {lesson.steps.map((step) => (
            <li key={step.title} className="flex flex-col gap-1 sm:flex-row sm:gap-5">
              <span className="text-accent font-display w-24 shrink-0 font-bold">
                {minutes(step.minutes)}
              </span>
              <span>
                <strong>{step.title}</strong>
                <span className="text-ink-muted block">{step.body}</span>
              </span>
            </li>
          ))}
        </ol>
      </section>
      <section>
        <h4 className="font-semibold">{t.exercise}</h4>
        <p className="mt-1">{lesson.exercise.question}</p>
        {/* Code reads from left to right in both languages. */}
        <pre
          dir="ltr"
          className="bg-surface-2 mt-3 overflow-x-auto rounded-xl p-4 text-start text-sm"
        >
          <code>{lesson.exercise.code}</code>
        </pre>
        <p className="mt-3">
          <strong>{t.answer}</strong> {lesson.exercise.answer}
        </p>
      </section>
      <section>
        <h4 className="mb-3 font-semibold">{t.mistakes}</h4>
        <ul className="list-disc ps-5">
          {lesson.mistakes.map((m) => (
            <li key={m}>{m}</li>
          ))}
        </ul>
      </section>
      <dl className="grid gap-4 md:grid-cols-3">
        {[
          [t.support, lesson.support],
          [t.stretch, lesson.stretch],
          [t.check, lesson.check],
        ].map(([label, text]) => (
          <div key={label} className="border-stroke rounded-xl border-2 p-4">
            <dt className="font-semibold">{label}</dt>
            <dd className="text-ink-muted mt-1">{text}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

export default async function CurriculumPage({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dictionary = await getDictionary(lang);
  const t = dictionary.curriculum;
  const c = getCurriculum(lang);
  const schools = `/${lang}/institutions/schools`;
  return (
    <>
      <section className="mx-auto w-full max-w-6xl px-4 py-14">
        <Link href={schools} className="text-ink-muted underline">
          {t.back}
        </Link>
        <h1 className="font-display mt-4 max-w-3xl text-4xl font-extrabold sm:text-5xl">
          {t.title}
        </h1>
        <p className="text-ink-muted mt-4 max-w-2xl text-lg">{t.body}</p>
        <div className="mt-6 flex flex-wrap gap-3">
          <ButtonLink href="#sample">{t.toSample}</ButtonLink>
          <ButtonLink href="#lesson" variant="secondary">
            {t.toLesson}
          </ButtonLink>
        </div>
      </section>

      <section className="border-stroke bg-surface-2/60 border-y">
        <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-14 lg:grid-cols-[3fr_2fr]">
          <div>
            <h2 className="font-display text-3xl font-extrabold">{t.howTitle}</h2>
            <ol className="mt-6 flex flex-col gap-5">
              {c.steps.map((step, i) => (
                <li key={step.title} className="flex gap-4">
                  <span
                    aria-hidden="true"
                    className="border-ink bg-accent text-accent-ink font-display grid size-9 shrink-0 place-items-center rounded-lg border-2 font-bold"
                  >
                    {formatNumber(i + 1, lang)}
                  </span>
                  <span>
                    <strong className="font-display text-lg">{step.title}</strong>
                    <span className="text-ink-muted block">{step.body}</span>
                  </span>
                </li>
              ))}
            </ol>
          </div>
          <div>
            <h2 className="font-display mb-6 text-3xl font-extrabold">{t.getTitle}</h2>
            <Points items={c.deliverables} />
          </div>
        </div>
      </section>

      <section id="sample" className="mx-auto w-full max-w-6xl scroll-mt-24 px-4 py-14">
        <h2 className="font-display text-3xl font-extrabold">{t.sampleTitle}</h2>
        <p className="text-ink-muted mt-2 max-w-2xl">{t.sampleBody}</p>
        {c.stages.map((stage) => (
          <div key={stage.id} className="mt-10">
            <h3 className="font-display text-2xl font-bold">{stage.title}</h3>
            <p className="text-ink-muted mt-1">{stage.body}</p>
            <div className="mt-4 flex flex-col gap-4">
              {stage.grades.map((grade) => (
                <GradePlan key={grade.id} grade={grade} locale={lang} t={t} />
              ))}
            </div>
          </div>
        ))}
      </section>

      <section id="lesson" className="mx-auto w-full max-w-4xl scroll-mt-24 px-4 pb-14">
        <h2 className="font-display text-3xl font-extrabold">{t.lessonTitle}</h2>
        <p className="text-ink-muted mt-2 max-w-2xl">{t.lessonBody}</p>
        <Lesson lesson={c.lesson} locale={lang} t={t} />
        <div className="mt-12 text-center">
          <h2 className="font-display text-2xl font-extrabold">{t.askTitle}</h2>
          <p className="text-ink-muted mt-2">{t.askBody}</p>
          <ButtonLink href={`${schools}#contact`} className="mt-5">
            {dictionary.institutions.contact}
          </ButtonLink>
        </div>
      </section>
    </>
  );
}
