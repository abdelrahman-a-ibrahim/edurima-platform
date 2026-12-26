/**
 * One person for the admin (#422): the account, what it has, its orders, and what
 * admins did to it before. The actions are in ``PersonActions``; places are given,
 * moved and ended in ``PersonPlaces`` (#434).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { type ReactNode, Suspense } from "react";

import { EmailList } from "@/components/admin/email-list";
import { PersonActions } from "@/components/admin/person-actions";
import { GivePlace, PlaceActions } from "@/components/admin/person-places";
import { PersonStateBadge } from "@/components/admin/person-state";
import { getLegalDoc, LEGAL_DOCS } from "@/content/legal";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { getPerson, listCohorts, listCourses, type PersonDetail } from "@/lib/admin";
import { formatDate, formatDateTime, formatMoney, formatNumber, interpolate } from "@/lib/format";

type Params = PageProps<"/[lang]/admin/people/[id]">["params"];

const ZONE = "Africa/Cairo";

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminPeople.title };
}

/** A titled card. */
function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-stroke bg-surface rounded-2xl border-2 p-5">
      <h2 className="font-display text-lg font-bold">{title}</h2>
      <div className="mt-3">{children}</div>
    </section>
  );
}

/** Groups and courses, each linked to its admin page. */
function Places({
  places,
  locale,
  a,
  action,
}: {
  places: PersonDetail["places"];
  locale: Locale;
  a: Dictionary["adminPeople"];
  /** What the admin can do with a place. */
  action?: (place: PersonDetail["places"][number]) => ReactNode;
}) {
  const ar = locale === "ar";
  const statuses: Record<string, string> = a.placeStatus;
  const sources: Record<string, string> = a.sources;
  return (
    <ul className="divide-stroke flex flex-col divide-y-2">
      {places.map((p) => (
        <li key={`${p.item_id}-${p.since}`} className="py-3 text-sm first:pt-0 last:pb-0">
          <Link
            href={`/${locale}/admin/${p.kind === "cohort" ? "cohorts" : "courses"}/${p.item_id}`}
            className="text-accent font-semibold"
          >
            {(ar ? p.course_title_ar : p.course_title_en) || a.gone}
          </Link>
          <span className="text-ink-muted block">
            {[
              p.kind === "course" ? a.recorded : ar ? p.group_ar : p.group_en,
              // What they teach has no enrollment of its own to describe.
              ...(p.source === "teaches"
                ? []
                : [
                    statuses[p.status] ?? p.status,
                    sources[p.source] ?? p.source,
                    formatDateTime(p.since, locale, ZONE),
                  ]),
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
          {action?.(p)}
        </li>
      ))}
    </ul>
  );
}

/** The whole page (request-time data). */
async function PersonView({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const [t, found, cohorts, courses] = await Promise.all([
    getDictionary(lang),
    getPerson(id),
    listCohorts(),
    listCourses(),
  ]);
  const a = t.adminPeople;
  if (!found.ok && found.reason === "missing") notFound();
  if (!found.ok) return <p className="text-ink-muted">{a.unavailable}</p>;
  const p = found.data;
  const when = (value: string | null) => (value ? formatDateTime(value, lang, ZONE) : a.never);
  const person = (id: string, name: string) => (
    <Link href={`/${lang}/admin/people/${id}`} className="text-accent font-semibold">
      <bdi>{name}</bdi>
    </Link>
  );

  // Label and value; rows without a value are left out.
  const facts: [string, ReactNode][] = [
    [a.email, p.email && <bdi dir="ltr">{p.email}</bdi>],
    [a.username, p.username && <bdi dir="ltr">{p.username}</bdi>],
    [a.guardian, p.guardian_id && person(p.guardian_id, p.guardian_name ?? "—")],
    [
      a.children,
      p.children.length > 0 && (
        <span className="flex flex-wrap gap-x-3">
          {p.children.map((c) => (
            <span key={c.id}>{person(c.id, c.name)}</span>
          ))}
        </span>
      ),
    ],
    [a.school, p.school_account && a.on],
    [a.phone, p.phone && <bdi dir="ltr">{p.phone}</bdi>],
    [a.joined, when(p.created_at)],
    [a.lastLogin, when(p.last_login_at)],
    [a.devices, formatNumber(p.devices, lang)],
    [a.twoStep, p.two_step ? a.on : a.off],
    [a.google, p.google && a.on],
  ];
  // Where they can get a place: groups with a free seat, and recorded courses on sale (#434).
  const had = new Set(p.places.filter((x) => x.status === "active").map((x) => x.item_id));
  const groups = (cohorts.ok ? cohorts.data : []).filter(
    (g) =>
      (g.status === "open" || g.status === "running") &&
      g.seats_taken < g.seat_limit &&
      !had.has(g.id),
  );
  const recorded = (courses.ok ? courses.data : []).filter(
    (c) => c.kind === "recorded" && c.status === "published" && !had.has(c.id),
  );
  const canStudy = p.role !== "admin" && p.state !== "suspended";
  const placeTexts = { adminPlaces: t.adminPlaces, errors: t.errors };

  const auditNames: Record<string, string> = t.adminAudit.actions;
  // The titles of the legal pages, by the keys that the records hold (#486).
  const legalNames: Record<string, string> = Object.fromEntries(
    LEGAL_DOCS.map((key) => [key, getLegalDoc(lang, key).title]),
  );
  const orderStatus: Record<string, string> = {
    pending: t.adminOrders.statusPending,
    paid: t.adminOrders.statusPaid,
    expired: t.adminOrders.statusExpired,
    failed: t.adminOrders.statusFailed,
    refunded: t.adminOrders.statusRefunded,
  };

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <div>
        <Link href={`/${lang}/admin/people`} className="text-accent text-sm font-semibold">
          {a.back}
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="font-display text-3xl font-extrabold">
            <bdi>{p.full_name}</bdi>
          </h1>
          <span className="bg-surface-2 rounded-full px-3 py-1 text-xs font-semibold">
            {a.roles[p.role]}
          </span>
          <PersonStateBadge state={p.state} label={a.states[p.state]} />
        </div>
      </div>

      <section className="border-stroke bg-surface rounded-2xl border-2 p-5">
        <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
          {facts
            .filter(([, value]) => value)
            .map(([label, value]) => (
              <div key={label}>
                <dt className="text-ink-muted">{label}</dt>
                <dd className="font-semibold break-words">{value}</dd>
              </div>
            ))}
        </dl>
      </section>

      <Card title={a.actions}>
        <PersonActions
          // A new state means new actions: start the form again.
          key={`${p.state}-${p.role}`}
          person={{ id: p.id, role: p.role, state: p.state, username: p.username }}
          t={{ adminPeople: a, errors: t.errors }}
        />
      </Card>

      {p.teaches.length > 0 && (
        <Card title={a.teaches}>
          <Places places={p.teaches} locale={lang} a={a} />
        </Card>
      )}
      <Card title={a.places}>
        {p.places.length > 0 ? (
          <Places
            places={p.places}
            locale={lang}
            a={a}
            action={(place) =>
              place.status === "active" && (
                <PlaceActions
                  userId={p.id}
                  place={place}
                  groups={canStudy ? groups.filter((g) => g.course_id === place.course_id) : []}
                  locale={lang}
                  t={placeTexts}
                />
              )
            }
          />
        ) : (
          <p className="text-ink-muted text-sm">{a.noPlaces}</p>
        )}
        {canStudy && (
          <GivePlace
            userId={p.id}
            groups={groups}
            courses={recorded}
            locale={lang}
            t={placeTexts}
          />
        )}
      </Card>
      <Card title={a.orders}>
        {p.orders.length === 0 ? (
          <p className="text-ink-muted text-sm">{a.noOrders}</p>
        ) : (
          <ul className="flex flex-col gap-2 text-sm">
            {p.orders.map((o) => (
              <li key={o.id} className="flex flex-wrap items-baseline justify-between gap-2">
                <Link
                  href={`/${lang}/admin/orders?order_number=${o.order_number}`}
                  className="text-accent font-mono font-semibold"
                >
                  <bdi dir="ltr">#{o.order_number}</bdi>
                </Link>
                <span className="text-ink-muted">
                  {[
                    formatMoney(o.amount_minor, o.currency, lang),
                    orderStatus[o.status] ?? o.status,
                    formatDateTime(o.created_at, lang, ZONE),
                    o.paid_by_other ? a.paidByOther : "",
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {p.organisations.length > 0 && (
        <Card title={a.organisations}>
          <ul className="flex flex-col gap-2 text-sm">
            {p.organisations.map((o) => (
              <li key={`${o.id}-${o.role}`}>
                <Link
                  href={`/${lang}/admin/organisations/${o.id}`}
                  className="text-accent font-semibold"
                >
                  <bdi>{o.name}</bdi>
                </Link>{" "}
                <span className="text-ink-muted">
                  · {(a.orgRoles as Record<string, string>)[o.role] ?? o.role}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Card title={t.adminEmails.personTitle}>
        <p className="text-ink-muted mb-3 text-sm">
          {p.email ? t.adminEmails.personBody : t.adminEmails.noAddress}
        </p>
        {p.emails.length > 0 && (
          <EmailList
            emails={p.emails}
            locale={lang}
            t={{ adminEmails: t.adminEmails, errors: t.errors }}
          />
        )}
        {p.email && p.emails.length === 0 && (
          <p className="text-ink-muted text-sm">{t.adminEmails.noEmails}</p>
        )}
      </Card>
      <Card title={a.terms}>
        {p.terms.length === 0 ? (
          <p className="text-ink-muted text-sm">{a.noTerms}</p>
        ) : (
          <ul className="flex flex-col gap-2 text-sm">
            {p.terms.map((r) => (
              <li key={r.created_at}>
                <span className="font-semibold">
                  {r.documents.map((d) => legalNames[d] ?? d).join(" · ")}
                </span>
                <span className="text-ink-muted block">
                  {[
                    formatDateTime(r.created_at, lang, ZONE),
                    a.termsPlaces[r.place],
                    interpolate(a.termsVersion, {
                      date: formatDate(r.text_version, lang, ZONE),
                      language: r.locale === "ar" ? t.auth.arabic : t.auth.english,
                    }),
                  ].join(" · ")}
                  {r.order_number && (
                    <>
                      {" · "}
                      <bdi dir="ltr" className="font-mono">
                        #{r.order_number}
                      </bdi>
                    </>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card title={a.changes}>
        {p.changes.length === 0 ? (
          <p className="text-ink-muted text-sm">{a.noChanges}</p>
        ) : (
          <ul className="flex flex-col gap-2 text-sm">
            {p.changes.map((c) => (
              <li key={c.created_at}>
                <span className="font-semibold">
                  {auditNames[c.action.replace(".", "_")] ?? c.action}
                </span>
                {typeof c.after.reason === "string" && (
                  <>
                    : <bdi>{c.after.reason}</bdi>
                  </>
                )}
                <span className="text-ink-muted block">
                  <bdi dir="ltr">{c.actor_email}</bdi> · {formatDateTime(c.created_at, lang, ZONE)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

export default function AdminPersonPage({ params }: { params: Params }) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <PersonView params={params} />
    </Suspense>
  );
}
