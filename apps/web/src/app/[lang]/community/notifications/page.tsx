/** The member's notices, and the switch for emails that every email links to (#359, #360). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { Badge } from "@/components/community/badges";
import { EmailSwitch, MarkAllRead } from "@/components/community/notice-controls";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { getMe, getNotices } from "@/lib/community";
import { ago } from "@/lib/community-view";
import { interpolate } from "@/lib/format";
import { requestTime } from "@/lib/learning";
import { requireUser } from "@/lib/session";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/community/notifications">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).community.noticesTitle };
}

/** The list and the switch (request-time data). */
async function Notices({ locale }: { locale: Locale }) {
  await connection();
  await requireUser(locale, `/${locale}/community/notifications`);
  const [t, notices, me] = await Promise.all([getDictionary(locale), getNotices(), getMe()]);
  const c = t.community;
  const strings = { community: c, errors: t.errors };
  // Under 18 (#375): the feed explains it.
  if (!me.ok && me.reason === "missing") redirect(`/${locale}/community`);
  if (!notices.ok || !me.ok) return <p className="text-ink-muted">{c.unavailable}</p>;
  const now = requestTime();
  return (
    <>
      {notices.data.some((n) => !n.read) && <MarkAllRead t={strings} />}
      {notices.data.length === 0 ? (
        <p className="border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-8 text-center">
          {c.noticesEmpty}
        </p>
      ) : (
        <ul className="mt-4 flex flex-col gap-3">
          {notices.data.map((notice) => (
            <li key={notice.id}>
              {/* The post opens at the comment itself. */}
              <Link
                href={`/${locale}/community/${notice.post_id}#comment-${notice.comment_id}`}
                className={cn(
                  "bg-surface hover:border-ink flex flex-col gap-1 rounded-2xl border-2 p-4 transition",
                  notice.read ? "border-stroke" : "border-accent",
                )}
              >
                <span className="flex flex-wrap items-center gap-2 font-semibold">
                  {interpolate(c.noticeKinds[notice.kind], {
                    // Isolated, so a Latin name does not turn an Arabic sentence around.
                    name: `\u2068${notice.actor.name || c.someone}\u2069`,
                  })}
                  {!notice.read && (
                    <Badge className="border-accent text-accent">{c.newBadge}</Badge>
                  )}
                </span>
                <span className="text-ink-muted break-words" dir="auto">
                  {notice.post_title}
                </span>
                <time dateTime={notice.created_at} className="text-ink-muted text-xs">
                  {ago(notice.created_at, now, locale)}
                </time>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <section className="border-stroke mt-10 border-t-2 pt-6">
        <h2 className="font-display mb-4 text-xl font-bold">{c.emailTitle}</h2>
        <EmailSwitch initial={me.data.email_notices} t={strings} />
      </section>
    </>
  );
}

export default async function NotificationsPage({
  params,
}: PageProps<"/[lang]/community/notifications">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = (await getDictionary(lang)).community;
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <nav className="mb-4 text-sm font-semibold">
        <Link href={`/${lang}/community`} className="inline-block py-1 underline">
          {t.backTo}
        </Link>
      </nav>
      <h1 className="font-display mb-6 text-3xl font-extrabold">{t.noticesTitle}</h1>
      <Suspense fallback={<div className="bg-surface-2 h-64 animate-pulse rounded-3xl" />}>
        <Notices locale={lang} />
      </Suspense>
    </section>
  );
}
