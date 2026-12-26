/**
 * Teach at Edurima (#476). Everybody can read how it works; somebody who is
 * logged in sees their invitation, their application, or the form to apply.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { Steps } from "@/components/institutions/steps";
import { ApplicationForm } from "@/components/teach/application-form";
import { InvitationAnswer } from "@/components/teach/invitation-answer";
import { Withdraw } from "@/components/teach/withdraw";
import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { formatDate, interpolate } from "@/lib/format";
import { getMyJoining, getMyProfile } from "@/lib/instructors";
import { pageMetadata } from "@/lib/page-info";
import { getCurrentUser } from "@/lib/session";

type Props = PageProps<"/[lang]/teach-with-us">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata("/teach-with-us", lang);
}

/** A title with a line under it, and what can be done about it. */
function Notice({
  title,
  body,
  children,
}: {
  title: string;
  body?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-start gap-4">
      <h2 className="font-display text-2xl font-extrabold">{title}</h2>
      {body && <p className="text-ink-muted">{body}</p>}
      {children}
    </div>
  );
}

/** What this visitor can do now (request-time data). */
async function MyPart({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const user = await getCurrentUser();
  const x = t.teach;
  if (!user) {
    return (
      <Notice title={x.loginTitle} body={x.loginBody}>
        <div className="flex flex-wrap gap-3">
          <ButtonLink href={`/${locale}/login?next=/${locale}/teach-with-us`}>{x.login}</ButtonLink>
          <ButtonLink href={`/${locale}/signup`} variant="secondary">
            {x.signup}
          </ButtonLink>
        </div>
      </Notice>
    );
  }
  const result = await getMyJoining();
  if (!result.ok) return <p className="text-ink-muted">{x.unavailable}</p>;
  const { application, invitation, blocked } = result.data;
  if (blocked === "already_staff") {
    // Approved a moment ago: this browser still has the student's session, which
    // can't open the teaching pages.
    const profile = user.role === "instructor" ? await getMyProfile() : null;
    if (profile && !profile.ok && profile.reason === "unavailable") {
      return (
        <Notice title={x.acceptedTitle} body={x.acceptedBody}>
          <ButtonLink href={`/${locale}/login?next=/${locale}/teaching/profile`}>
            {x.acceptedNext}
          </ButtonLink>
        </Notice>
      );
    }
    return (
      <Notice title={x.staffTitle} body={x.staffBody}>
        {user.role === "instructor" && (
          <ButtonLink href={`/${locale}/teaching`}>{x.staffLink}</ButtonLink>
        )}
      </Notice>
    );
  }
  // Parents are here for their children: show them that, not a way to teach.
  if (blocked === "has_children") {
    return (
      <Notice title={x.parentTitle} body={x.blocked.has_children}>
        <ButtonLink href={`/${locale}/family`}>{t.family.open}</ButtonLink>
      </Notice>
    );
  }
  if (blocked) return <Notice title={x.blockedTitle} body={x.blocked[blocked]} />;
  const texts = { teach: x, errors: t.errors };
  const day = (value: string) => formatDate(value, locale, "Africa/Cairo");
  if (invitation) {
    return (
      <Notice
        title={x.invitedTitle}
        body={interpolate(x.invitedBody, { date: day(invitation.expires_at) })}
      >
        <InvitationAnswer locale={locale} t={texts} />
      </Notice>
    );
  }
  if (application?.status === "waiting") {
    return (
      <Notice
        title={x.waitingTitle}
        body={interpolate(x.waitingBody, {
          date: day(application.created_at),
          email: user.email ?? "",
        })}
      >
        <p className="font-semibold" dir="auto">
          {application.topic}
        </p>
        <Withdraw t={texts} />
      </Notice>
    );
  }
  if (application?.status === "rejected") {
    return (
      <Notice title={x.refusedTitle}>
        <p className="font-semibold">{x.refusedReason}</p>
        <p className="border-stroke w-full border-s-4 ps-4 whitespace-pre-line" dir="auto">
          {application.reason}
        </p>
        <p className="text-ink-muted">{x.refusedBody}</p>
        {/* Starts from what they wrote, folded away until they want it. */}
        <details className="w-full">
          <summary className="text-accent w-fit cursor-pointer font-semibold">{x.again}</summary>
          <div className="mt-5">
            <ApplicationForm initial={application} t={texts} />
          </div>
        </details>
      </Notice>
    );
  }
  return (
    <Notice title={x.formTitle}>
      <ApplicationForm t={texts} />
    </Notice>
  );
}

export default async function TeachWithUsPage({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const x = t.teach;
  return (
    <>
      <section className="relative overflow-hidden">
        <div className="bg-blueprint pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="relative mx-auto grid w-full max-w-6xl gap-10 px-4 py-14 lg:grid-cols-2">
          <div>
            <p className="text-teal-ink font-semibold">{x.title}</p>
            <h1 className="font-display mt-2 text-4xl font-extrabold sm:text-5xl">{x.heroTitle}</h1>
            <p className="text-ink-muted mt-4 max-w-xl text-lg">{x.heroBody}</p>
          </div>
          <div className="border-ink bg-surface min-w-0 self-start rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]">
            <Suspense fallback={<div className="bg-surface-2 h-64 animate-pulse rounded-2xl" />}>
              <MyPart locale={lang} t={t} />
            </Suspense>
          </div>
        </div>
      </section>
      <Steps locale={lang} t={x} />
    </>
  );
}
