/**
 * Courses page, "Recorded courses" and "Workshops" tabs. While a type is not
 * launched (see config/features.ts) it shows the under-construction view.
 */
import { notFound } from "next/navigation";

import { CourseTabs, type CourseTab } from "@/components/catalog/course-tabs";
import { UnderConstruction } from "@/components/catalog/under-construction";
import { isAvailable } from "@/config/features";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

// URL segment -> feature key.
const TYPES: Record<string, Exclude<CourseTab, "liveCourses">> = {
  recorded: "recordedCourses",
  workshops: "workshops",
};

// Only these two URLs exist (prerendered for both languages).
export function generateStaticParams() {
  return Object.keys(TYPES).map((type) => ({ type }));
}

export default async function CourseTypePage({ params }: PageProps<"/[lang]/courses/[type]">) {
  const { lang, type } = await params;
  const key = TYPES[type];
  if (!isLocale(lang) || !key) notFound();
  const t = await getDictionary(lang);

  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-14">
      <h1 className="font-display text-4xl font-extrabold">{t.courses.title}</h1>
      <p className="text-ink-muted mt-2 max-w-2xl">{t.courses.body}</p>
      <div className="mt-8">
        <CourseTabs locale={lang} t={t} active={key} />
      </div>
      <div className="mt-8">
        {/* Real listing replaces this when the type launches (recorded: phase 2). */}
        {!isAvailable(key) && (
          <UnderConstruction
            locale={lang}
            t={t}
            name={t.products[key].name}
            description={t.products[key].body}
          />
        )}
      </div>
    </section>
  );
}
