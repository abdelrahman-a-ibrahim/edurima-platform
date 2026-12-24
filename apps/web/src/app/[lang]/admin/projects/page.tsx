/** Every project with an organisation (#385): open ones first, the nearest date on top. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ProjectStatus } from "@/components/admin/organisations/project-status";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listProjects } from "@/lib/admin";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/projects">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminProjects.title };
}

/** The list (request-time data). */
async function ProjectList({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listProjects()]);
  const p = t.adminProjects;
  if (!result.ok) return <p className="text-ink-muted">{p.unavailable}</p>;
  if (result.data.length === 0) {
    return (
      <p className="border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-8 text-center">
        {p.noneAnywhere}{" "}
        <Link href={`/${locale}/admin/organisations`} className="text-accent font-semibold">
          {t.adminOrganisations.title}
        </Link>
      </p>
    );
  }
  return (
    <ul className="flex flex-col gap-3">
      {result.data.map((project) => (
        <li key={project.id}>
          <Link
            href={`/${locale}/admin/organisations/${project.organisation_id}#projects`}
            className="border-stroke bg-surface hover:border-ink block rounded-2xl border-2 p-4 transition"
          >
            <span className="font-semibold">
              <bdi>{project.title}</bdi>
            </span>
            <span className="text-ink-muted">
              {" "}
              · <bdi>{project.organisation_name}</bdi>
            </span>
            <ProjectStatus project={project} locale={locale} t={p} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

export default async function ProjectsPage({ params }: PageProps<"/[lang]/admin/projects">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const p = (await getDictionary(lang)).adminProjects;
  return (
    <div className="max-w-4xl">
      <h1 className="font-display text-3xl font-extrabold">{p.title}</h1>
      <p className="text-ink-muted mt-2 mb-6 max-w-2xl">{p.body}</p>
      <Suspense fallback={<div className="bg-surface-2 h-60 animate-pulse rounded-2xl" />}>
        <ProjectList locale={lang} />
      </Suspense>
    </div>
  );
}
