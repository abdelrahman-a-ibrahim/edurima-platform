/**
 * The second step for someone who is logged in (#402): from the settings page,
 * or on the way to the pages of an organisation, which need it. `next` is where
 * they go after it.
 */
import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { SecondStep } from "@/components/auth/second-step";
import { ButtonLink } from "@/components/ui/button";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { safeNext } from "@/lib/format";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/two-step">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).settings.secondStepTitle, robots: { index: false } };
}

/** The form, or how to get a password first (request-time data). */
async function Step({ params, searchParams }: Props) {
  await connection();
  const [{ lang }, query] = await Promise.all([params, searchParams]);
  if (!isLocale(lang)) notFound();
  const settings = `/${lang}/settings`;
  const next = safeNext(typeof query.next === "string" ? query.next : null, lang, settings);
  const user = await requireUser(lang, `/${lang}/two-step?next=${encodeURIComponent(next)}`);
  // A child's account has a guardian or a school instead.
  if (user.managed) redirect(settings);
  const t = await getDictionary(lang);
  const forStaff = next.startsWith(`/${lang}/organisations`);
  return (
    <>
      <p className="text-ink-muted mt-2 mb-6">
        {forStaff ? t.settings.secondStepStaff : t.settings.secondStepBody}
      </p>
      <div className="border-stroke bg-surface rounded-3xl border-2 p-6">
        {user.has_password ? (
          <SecondStep next={next} t={{ auth: t.auth, errors: t.errors }} />
        ) : (
          <div className="flex flex-col items-start gap-4">
            <p>{t.settings.secondStepNoPassword}</p>
            <ButtonLink href={`/${lang}/forgot-password`}>{t.settings.noPasswordLink}</ButtonLink>
          </div>
        )}
      </div>
    </>
  );
}

export default async function TwoStepPage(props: Props) {
  const { lang } = await props.params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-md px-4 py-12">
      <h1 className="font-display text-3xl font-extrabold">{t.settings.secondStepTitle}</h1>
      <Suspense fallback={<div className="bg-surface-2 mt-6 h-64 animate-pulse rounded-3xl" />}>
        <Step {...props} />
      </Suspense>
    </section>
  );
}
