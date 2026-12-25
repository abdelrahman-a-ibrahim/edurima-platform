/** One class (#382): its people, and for a manager everything that changes them. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { AccountsForm } from "@/components/organisations/accounts-form";
import { AddMembers } from "@/components/organisations/add-members";
import { ClassGroups } from "@/components/organisations/class-groups";
import { ClassForm } from "@/components/organisations/class-form";
import { InvitationList } from "@/components/organisations/invitation-list";
import { InviteForm } from "@/components/organisations/invite-form";
import { PeopleTable } from "@/components/organisations/people-table";
import { ButtonLink } from "@/components/ui/button";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listCohorts } from "@/lib/admin";
import { formatNumber, interpolate } from "@/lib/format";
import { getClass, getOrganisationHome, secondStepPath } from "@/lib/organisations";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/organisations/[id]/classes/[classId]">["params"];

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).organisation.classes, robots: { index: false } };
}

/** The class (request-time data). */
async function OneClass({ params }: { params: Params }) {
  await connection();
  const { lang, id, classId } = await params;
  if (!isLocale(lang)) notFound();
  const up = `/${lang}/organisations/${id}`;
  await requireUser(lang, `${up}/classes/${classId}`);
  const [t, result] = await Promise.all([getDictionary(lang), getClass(classId)]);
  const o = t.organisation;
  if (!result.ok && result.reason === "missing") notFound();
  // Staff show who they are twice before they see students (#402).
  if (!result.ok && result.reason === "second_step")
    redirect(secondStepPath(lang, `${up}/classes/${classId}`));
  if (!result.ok) return <p className="text-ink-muted">{o.unavailable}</p>;
  const found = result.data;
  // The address names both: a class of another organisation doesn't belong here.
  if (found.organisation_id !== id) notFound();

  // Managers can also move people who already belong to the organisation.
  const home = found.manager ? await getOrganisationHome(id) : null;
  const inClass = new Set(found.people.map((p) => p.member_id));
  const others = home?.ok
    ? [...home.data.without_class, ...home.data.staff].filter((p) => !inClass.has(p.member_id))
    : [];
  const agreement = home?.ok ? home.data.agreements.filter((a) => a.id === found.agreement_id) : [];
  const open = found.state === "running" || found.state === "upcoming";
  // Our admins also choose who teaches the live courses (#383).
  const live = found.courses.filter((c) => c.kind === "live");
  const cohorts = found.admin && live.length > 0 ? await listCohorts() : null;
  const groups = cohorts?.ok ? cohorts.data.filter((g) => g.status === "private") : [];
  const chosen = Object.fromEntries(found.groups.map((g) => [g.course_id, g.cohort_id]));
  const text = { organisation: o, errors: t.errors, adminCohorts: t.adminCohorts };
  return (
    <div className="flex flex-col gap-10">
      <header>
        <Link href={up} className="text-accent text-sm font-semibold">
          <bdi>{found.organisation_name}</bdi>
        </Link>
        <h1 className="font-display mt-2 text-4xl font-extrabold">
          <bdi>{found.name}</bdi>
        </h1>
        <p className="text-ink-muted mt-1">
          {interpolate(o.studentCount, { n: formatNumber(found.students, lang) })} ·{" "}
          {o.states[found.state]}
        </p>
        {found.courses.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-2">
            {found.courses.map((c) => (
              <li key={c.id} className="bg-surface-2 rounded-full px-3 py-1 text-sm">
                {lang === "ar" ? c.title_ar : c.title_en}
                {found.groups
                  .filter((g) => g.course_id === c.id)
                  .map((g) => (
                    <span key={g.cohort_id} className="text-ink-muted">
                      {" "}
                      · {interpolate(o.group, { name: lang === "ar" ? g.name_ar : g.name_en })}
                    </span>
                  ))}
              </li>
            ))}
          </ul>
        )}
        {found.students > 0 && (
          <ButtonLink
            href={`${up}/classes/${classId}/progress`}
            variant="secondary"
            className="mt-5"
          >
            {t.classProgress.open}
          </ButtonLink>
        )}
      </header>

      <section>
        <h2 className="font-display mb-4 text-2xl font-extrabold">{o.people}</h2>
        {found.people.length > 0 ? (
          <PeopleTable
            people={found.people}
            organisationId={id}
            classId={classId}
            manager={found.manager}
            t={text}
          />
        ) : (
          <p className="border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6">
            {o.noPeople}
          </p>
        )}
      </section>

      {found.invitations.length > 0 && (
        <section>
          <h2 className="font-display mb-4 text-2xl font-extrabold">{o.invitations}</h2>
          <InvitationList
            invitations={found.invitations}
            organisationId={id}
            locale={lang}
            t={text}
          />
        </section>
      )}

      {found.manager && (
        <section className="flex flex-col gap-5">
          <h2 className="font-display text-2xl font-extrabold">{o.addPeople}</h2>
          {!open && <p className="text-ink-muted">{o.closed}</p>}
          {open && (
            <InviteForm
              organisationId={id}
              classId={classId}
              roles={["student", "teacher"]}
              school={found.org_type === "school"}
              locale={lang}
              t={text}
            />
          )}
          {open && found.org_type === "school" && (
            <AccountsForm
              classId={classId}
              consentVersion={found.consent_version}
              locale={lang}
              t={text}
            />
          )}
          {open && others.length > 0 && (
            <AddMembers classId={classId} people={others} locale={lang} t={text} />
          )}
          {cohorts?.ok && (
            <ClassGroups
              classId={classId}
              courses={live}
              chosen={chosen}
              groups={groups}
              locale={lang}
              t={text}
            />
          )}
          <ClassForm
            organisationId={id}
            agreements={agreement}
            current={{
              id: classId,
              name: found.name,
              course_ids: found.course_ids,
              students: found.students,
            }}
            locale={lang}
            t={text}
          />
        </section>
      )}
    </div>
  );
}

export default function ClassPage({
  params,
}: PageProps<"/[lang]/organisations/[id]/classes/[classId]">) {
  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <OneClass params={params} />
      </Suspense>
    </section>
  );
}
