/**
 * Courses page, "Live courses" tab (the default). Live courses are launched;
 * the list of open cohorts arrives with #93. Until the first cohort is
 * published, it shows an "opening very soon" invitation to sign up.
 */
import { notFound } from "next/navigation";

import { CourseTabs } from "@/components/catalog/course-tabs";
import { ButtonLink } from "@/components/ui/button";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function CoursesPage({ params }: PageProps<"/[lang]/courses">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);

  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-14">
      <h1 className="font-display text-4xl font-extrabold">{t.courses.title}</h1>
      <p className="text-ink-muted mt-2 max-w-2xl">{t.courses.body}</p>
      <div className="mt-8">
        <CourseTabs locale={lang} t={t} active="liveCourses" />
      </div>
      {/* Placeholder until cohorts are listed from the API (#93). */}
      <div className="border-ink bg-surface mt-8 flex flex-col items-start gap-4 rounded-3xl border-2 p-8 shadow-[var(--shadow-chunky)]">
        <h2 className="font-display text-2xl font-bold">{t.courses.liveEmptyTitle}</h2>
        <p className="text-ink-muted max-w-xl">{t.courses.liveEmptyBody}</p>
        <ButtonLink href={`/${lang}/signup`}>{t.nav.signup}</ButtonLink>
      </div>
    </section>
  );
}
