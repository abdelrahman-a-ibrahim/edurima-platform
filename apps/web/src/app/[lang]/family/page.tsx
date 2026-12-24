/**
 * Family (#373): a guardian creates and looks after their children's accounts.
 * A child who opens it is told that this page is for their parent or guardian.
 * Each child has a summary with a link to the full progress (#378).
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { AddChild } from "@/components/family/add-child";
import { ChildCard } from "@/components/family/child-card";
import { ChildSummary } from "@/components/family/child-summary";
import { WeeklyEmail } from "@/components/family/weekly-email";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cairoToday } from "@/lib/family";
import {
  getChildProgress,
  getFamilyRules,
  getWeeklyEmail,
  listChildren,
} from "@/lib/family-server";
import { formatNumber, interpolate } from "@/lib/format";
import { getChildPoints } from "@/lib/points";
import { requireUser } from "@/lib/session";

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: PageProps<"/[lang]/family">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).family.title, robots: { index: false } };
}

/** The visitor's children and the form (request-time). */
async function Family({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const user = await requireUser(locale, `/${locale}/family`);
  const note = "border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6";
  if (user.managed) return <p className={note}>{t.family.forGuardians}</p>;
  if (user.role !== "student") return <p className={note}>{t.family.notForStaff}</p>;
  const [rules, children] = await Promise.all([getFamilyRules(), listChildren()]);
  if (!rules || !children.ok) return <p className={note}>{t.family.unavailable}</p>;

  const text = { family: t.family, points: t.points, errors: t.errors };
  // One guardian has a handful of children, so two requests each are fine.
  const [points, reports, weekly] = await Promise.all([
    Promise.all(children.data.map((child) => getChildPoints(child.id))),
    Promise.all(children.data.map((child) => getChildProgress(child.id))),
    getWeeklyEmail(),
  ]);
  const today = cairoToday();
  return (
    <div className="flex flex-col gap-8">
      <p className="text-ink-muted -mt-4">
        {interpolate(t.family.rule, { n: formatNumber(rules.consent_age, locale) })}
      </p>
      {children.data.length > 0 && (
        <ul className="flex flex-col gap-5">
          {children.data.map((child, i) => (
            <ChildCard
              key={child.id}
              child={child}
              locale={locale}
              rules={rules}
              today={today}
              onBoard={points[i]?.guardian_allows ?? null}
              summary={<ChildSummary report={reports[i]!} id={child.id} locale={locale} t={t} />}
              t={text}
            />
          ))}
        </ul>
      )}
      {children.data.length > 0 && weekly !== null && (
        <section id="weekly-email" className="scroll-mt-24">
          <h2 className="font-display mb-3 text-2xl font-extrabold">{t.progress.emailTitle}</h2>
          <WeeklyEmail initial={weekly} t={{ progress: t.progress, errors: t.errors }} />
        </section>
      )}
      <AddChild locale={locale} rules={rules} today={today} t={text} />
    </div>
  );
}

export default async function FamilyPage({ params }: PageProps<"/[lang]/family">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="font-display text-4xl font-extrabold">{t.family.title}</h1>
      <p className="text-ink-muted mt-1 mb-8">{t.family.body}</p>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Family locale={lang} t={t} />
      </Suspense>
    </section>
  );
}
