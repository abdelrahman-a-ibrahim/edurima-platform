/** One organisation (#381): its details, then its agreements. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { Agreements } from "@/components/admin/organisations/agreements";
import { OrganisationForm } from "@/components/admin/organisations/organisation-form";
import { Projects } from "@/components/admin/organisations/projects";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getOrganisation, listCourses, listProjects } from "@/lib/admin";

type Params = PageProps<"/[lang]/admin/organisations/[id]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminOrganisations.title };
}

/** The form and the agreements (request-time data). */
async function Organisation({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const [t, found, courses, projects] = await Promise.all([
    getDictionary(lang),
    getOrganisation(id),
    listCourses(),
    listProjects(id),
  ]);
  const a = t.adminOrganisations;
  if (!found.ok && found.reason === "missing") notFound();
  if (!found.ok || !courses.ok || !projects.ok)
    return <p className="text-ink-muted">{a.unavailable}</p>;
  const organisation = found.data;

  // An archived course shows only where an agreement already has it.
  const used = new Set(organisation.agreements.flatMap((g) => g.course_ids));
  const choices = courses.data
    .filter((c) => c.status !== "archived" || used.has(c.id))
    .map((c) => ({
      id: c.id,
      title: lang === "ar" ? c.title_ar : c.title_en,
      published: c.status === "published",
      young: c.audience === "young",
    }));
  const text = { adminOrganisations: a, errors: t.errors };
  return (
    <div className="max-w-4xl">
      <Link href={`/${lang}/admin/organisations`} className="text-accent text-sm font-semibold">
        {a.back}
      </Link>
      <h1 className="font-display mt-2 mb-6 text-3xl font-extrabold">
        <bdi>{organisation.name}</bdi>
      </h1>
      <p className="-mt-3 mb-6">
        {/* The same page its managers use; an admin sees and changes everything there. */}
        <Link
          href={`/${lang}/organisations/${organisation.id}`}
          className="text-accent font-semibold underline"
        >
          {a.openClasses}
        </Link>
      </p>
      <OrganisationForm organisation={organisation} locale={lang} t={text} />
      <Agreements
        organisationId={organisation.id}
        agreements={organisation.agreements}
        courses={choices}
        locale={lang}
        t={text}
      />
      <Projects
        organisationId={organisation.id}
        projects={projects.data}
        locale={lang}
        t={{ adminProjects: t.adminProjects, adminFiles: t.adminFiles, errors: t.errors }}
      />
    </div>
  );
}

export default function OrganisationPage({
  params,
}: PageProps<"/[lang]/admin/organisations/[id]">) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <Organisation params={params} />
    </Suspense>
  );
}
