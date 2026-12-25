/**
 * An organisation's page (#382). A manager sees agreements with their seats,
 * classes and people; a teacher only their own classes. The API decides which.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { share } from "@/components/organisations/class-progress";
import { ClassForm } from "@/components/organisations/class-form";
import { InvitationList } from "@/components/organisations/invitation-list";
import { InviteForm } from "@/components/organisations/invite-form";
import { PeopleTable } from "@/components/organisations/people-table";
import { buttonClass } from "@/components/ui/button";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatDate, formatNumber, interpolate } from "@/lib/format";
import { getClassSummaries, getOrganisationHome, secondStepPath } from "@/lib/organisations";
import { publicApiUrl } from "@/lib/runtime-config";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/organisations/[id]">["params"];

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).organisation.listTitle, robots: { index: false } };
}

/** Everything on the page (request-time data). */
async function Home({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const here = `/${lang}/organisations/${id}`;
  await requireUser(lang, here);
  const [t, result, progress] = await Promise.all([
    getDictionary(lang),
    getOrganisationHome(id),
    getClassSummaries(id),
  ]);
  // Without the numbers the page still works, so an error there only hides them.
  const numbers = new Map((progress.ok ? progress.data : []).map((s) => [s.class_id, s]));
  const o = t.organisation;
  if (!result.ok && result.reason === "missing") notFound();
  // Staff show who they are twice before they see students (#402).
  if (!result.ok && result.reason === "second_step") redirect(secondStepPath(lang, here));
  if (!result.ok) return <p className="text-ink-muted">{o.unavailable}</p>;
  const home = result.data;
  const text = { organisation: o, errors: t.errors };
  const n = (value: number) => formatNumber(value, lang);
  // Classes and people are added only while an agreement is ahead or running.
  const open = home.agreements.filter((a) => a.state === "running" || a.state === "upcoming");
  const heading = "font-display mb-4 text-2xl font-extrabold";
  const empty = "border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6";
  return (
    <div className="flex flex-col gap-12">
      <header>
        <h1 className="font-display text-4xl font-extrabold">
          <bdi>{home.name}</bdi>
        </h1>
        <p className="text-ink-muted mt-1">{home.manager ? o.manageBody : o.teachBody}</p>
      </header>

      {home.manager && (
        <section>
          <h2 className={heading}>{o.agreements}</h2>
          {home.agreements.length === 0 && <p className={empty}>{o.noAgreements}</p>}
          <ul className="grid gap-4 sm:grid-cols-2">
            {home.agreements.map((a) => (
              <li key={a.id} className="border-stroke bg-surface rounded-2xl border-2 p-5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="font-semibold">
                    <bdi>{a.title}</bdi>
                  </h3>
                  <span className="border-stroke bg-surface-2 rounded-full border px-2.5 py-0.5 text-xs font-semibold">
                    {o.states[a.state]}
                  </span>
                </div>
                <p className="text-ink-muted mt-1 text-sm">
                  {interpolate(o.until, { date: formatDate(a.ends_on, lang, "UTC") })}
                </p>
                <p className="mt-3 text-sm font-semibold">
                  {interpolate(o.seats, { used: n(a.seats_used), all: n(a.seats) })}
                </p>
                <div className="bg-surface-2 mt-2 h-2 overflow-hidden rounded-full" aria-hidden>
                  <div
                    className="bg-teal h-full"
                    style={{ width: `${Math.min(100, (a.seats_used / a.seats) * 100)}%` }}
                  />
                </div>
                {/* Teachers and managers have places of their own (#413). */}
                <p className="text-ink-muted mt-2 text-sm">
                  {interpolate(o.staffPlaces, { used: n(a.staff_used), all: n(a.staff_places) })}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-2xl font-extrabold">{o.classes}</h2>
          {[...numbers.values()].some((s) => s.students > 0) && (
            <a
              href={`${publicApiUrl()}/organisations/${id}/progress.csv?locale=${lang}`}
              className={buttonClass("pill", "h-9 px-3 text-sm")}
            >
              {t.classProgress.exportAll}
            </a>
          )}
        </div>
        {home.classes.length === 0 && <p className={empty}>{o.noClasses}</p>}
        <ul className="grid gap-4 sm:grid-cols-2">
          {home.classes.map((c) => (
            <li key={c.id}>
              <Link
                href={`${here}/classes/${c.id}`}
                className="border-stroke bg-surface hover:border-ink block h-full rounded-2xl border-2 p-5"
              >
                <span className="font-display text-lg font-bold">
                  <bdi>{c.name}</bdi>
                </span>
                <span className="text-ink-muted mt-1 block text-sm">
                  {interpolate(o.studentCount, { n: n(c.students) })} · {o.states[c.state]}
                </span>
                {c.students > 0 && numbers.has(c.id) && (
                  <span className="mt-1 block text-sm">
                    {interpolate(t.classProgress.classLine, {
                      lessons: share(numbers.get(c.id)!.lessons, lang),
                      exercises: share(numbers.get(c.id)!.exercises, lang),
                    })}
                  </span>
                )}
                {c.teachers.length > 0 && (
                  <span className="mt-1 block text-sm">
                    <bdi>{c.teachers.join(" · ")}</bdi>
                  </span>
                )}
              </Link>
            </li>
          ))}
        </ul>
        {home.manager && open.length > 0 && (
          <div className="mt-5">
            <ClassForm organisationId={id} agreements={open} locale={lang} t={text} />
          </div>
        )}
      </section>

      {home.manager && (
        <section className="flex flex-col gap-5">
          <h2 className="font-display text-2xl font-extrabold">{o.staff}</h2>
          {home.staff.length > 0 && (
            <PeopleTable people={home.staff} organisationId={id} manager t={text} />
          )}
          <InviteForm
            organisationId={id}
            roles={["teacher", "manager"]}
            school={home.org_type === "school"}
            locale={lang}
            t={text}
          />
        </section>
      )}

      {home.without_class.length > 0 && (
        <section>
          <h2 className={heading}>{o.withoutClass}</h2>
          <p className="text-ink-muted -mt-2 mb-4 text-sm">{o.withoutClassBody}</p>
          <PeopleTable people={home.without_class} organisationId={id} manager t={text} />
        </section>
      )}

      {home.invitations.length > 0 && (
        <section>
          <h2 className={heading}>{o.invitations}</h2>
          <InvitationList
            invitations={home.invitations}
            organisationId={id}
            locale={lang}
            t={text}
          />
        </section>
      )}
    </div>
  );
}

export default function OrganisationPage({ params }: PageProps<"/[lang]/organisations/[id]">) {
  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Home params={params} />
      </Suspense>
    </section>
  );
}
