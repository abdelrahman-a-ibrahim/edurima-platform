/** Create a course (#213). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CourseForm } from "@/components/admin/course-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/courses/new">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCourses.newTitle };
}

export default async function NewCoursePage({ params }: PageProps<"/[lang]/admin/courses/new">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div className="max-w-4xl">
      <Link href={`/${lang}/admin/courses`} className="text-accent text-sm font-semibold">
        {t.adminCourses.back}
      </Link>
      <h1 className="font-display mt-2 mb-6 text-3xl font-extrabold">{t.adminCourses.newTitle}</h1>
      <CourseForm locale={lang} t={{ adminCourses: t.adminCourses, errors: t.errors }} />
    </div>
  );
}
