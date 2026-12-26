/**
 * Account settings (#226): name and email language, changing the email (#435) and
 * password (#251), where the account is signed in (#468), the calendar address (#457),
 * downloading or deleting my data (#159). Login required; linked from the account
 * menu and from the footer of every email.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CalendarAddress } from "@/components/settings/calendar-address";
import { EmailForm } from "@/components/settings/email-form";
import { OwnAccount } from "@/components/settings/own-account";
import { PasswordForm } from "@/components/settings/password-form";
import { PrivacySection } from "@/components/settings/privacy-section";
import { ScrollToLinked } from "@/components/settings/scroll-to-linked";
import { SecondStepOff } from "@/components/settings/second-step-off";
import { SettingsForm } from "@/components/settings/settings-form";
import { SignIns } from "@/components/settings/sign-ins";
import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { getCalendarSince } from "@/lib/calendar";
import { canOwnAccount } from "@/lib/family-server";
import { publicApiUrl } from "@/lib/runtime-config";
import { requireUser } from "@/lib/session";
import { getSignIns, signInRow } from "@/lib/sign-ins";

/** Private page: titled, never indexed. */
export async function generateMetadata({
  params,
}: PageProps<"/[lang]/settings">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).settings.title, robots: { index: false } };
}

/**
 * Instead of "change password" for accounts created with Google (#82): the
 * first password is set through the emailed link, which proves the mailbox.
 */
function NoPassword({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <div className="border-stroke bg-surface flex flex-col items-start gap-4 rounded-3xl border-2 p-6">
      <h2 className="font-display text-2xl font-extrabold">{t.settings.noPasswordTitle}</h2>
      <p className="text-ink-muted text-sm">{t.settings.noPasswordBody}</p>
      <ButtonLink href={`/${locale}/forgot-password`} variant="secondary">
        {t.settings.noPasswordLink}
      </ButtonLink>
    </div>
  );
}

/** Two-step sign-in: on or off, and the way to change it (#402). */
function SecondStepCard({
  user,
  locale,
  t,
}: {
  user: { mfa_enabled: boolean; role: string };
  locale: Locale;
  t: Dictionary;
}) {
  const s = t.settings;
  return (
    <div className="border-stroke bg-surface flex flex-col items-start gap-4 rounded-3xl border-2 p-6">
      <h2 className="font-display text-2xl font-extrabold">{s.secondStepTitle}</h2>
      <p className="text-ink-muted text-sm">
        {user.mfa_enabled ? s.secondStepOn : s.secondStepBody}
      </p>
      {!user.mfa_enabled && (
        <ButtonLink
          href={`/${locale}/two-step?next=${encodeURIComponent(`/${locale}/settings`)}`}
          variant="secondary"
        >
          {t.auth.mfaEnableSubmit}
        </ButtonLink>
      )}
      {/* Admins and instructors can't be without it. */}
      {user.mfa_enabled && user.role === "student" && (
        <SecondStepOff
          locale={locale}
          t={{
            settings: s,
            errors: t.errors,
            auth: { mfaCode: t.auth.mfaCode, mfaCodeHint: t.auth.mfaCodeHint },
          }}
        />
      )}
    </div>
  );
}

/** The form with the visitor's own data (request-time). */
async function Settings({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const user = await requireUser(locale, `/${locale}/settings`);
  // Only an account of a guardian or a school can be taken over (#412).
  const [canOwn, since, signIns] = await Promise.all([
    user.managed && canOwnAccount(),
    getCalendarSince(),
    getSignIns(),
  ]);
  return (
    <div className="flex flex-col gap-8">
      <ScrollToLinked />
      {canOwn && (
        <OwnAccount
          t={{
            settings: t.settings,
            errors: t.errors,
            auth: { show: t.auth.show, hide: t.auth.hide },
          }}
        />
      )}
      <SettingsForm user={user} t={{ settings: t.settings, errors: t.errors }} />
      {user.has_password ? (
        <>
          {/* A child's or a school's account has no email of its own (#373). */}
          {!user.managed && <EmailForm t={{ settings: t.settings, errors: t.errors }} />}
          <PasswordForm t={{ settings: t.settings, errors: t.errors, auth: t.auth }} />
        </>
      ) : (
        <NoPassword locale={locale} t={t} />
      )}
      {!user.managed && <SecondStepCard user={user} locale={locale} t={t} />}
      <SignIns
        rows={signIns && signIns.map((x) => signInRow(x, locale, t.signIns))}
        t={{ signIns: t.signIns, errors: t.errors }}
      />
      {/* Guardians: their children's accounts (#373). */}
      {user.role === "student" && !user.managed && (
        <div className="border-stroke bg-surface flex flex-col items-start gap-4 rounded-3xl border-2 p-6">
          <h2 className="font-display text-2xl font-extrabold">{t.family.title}</h2>
          <p className="text-ink-muted text-sm">{t.family.body}</p>
          <ButtonLink href={`/${locale}/family`} variant="secondary">
            {t.family.open}
          </ButtonLink>
        </div>
      )}
      {/* A calendar that follows the schedule (#457). */}
      <CalendarAddress
        since={since}
        apiUrl={publicApiUrl()}
        locale={locale}
        t={{ calendar: t.calendar, errors: t.errors }}
      />
      <PrivacySection
        locale={locale}
        hasPassword={user.has_password}
        canDelete={!user.managed}
        t={{ settings: t.settings, errors: t.errors, auth: t.auth }}
      />
    </div>
  );
}

export default async function SettingsPage({ params }: PageProps<"/[lang]/settings">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="font-display text-4xl font-extrabold">{t.settings.title}</h1>
      <p className="text-ink-muted mt-1 mb-8">{t.settings.body}</p>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Settings locale={lang} t={t} />
      </Suspense>
    </section>
  );
}
