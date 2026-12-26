/** The instructor's own public profile (#466): what visitors see, the photo, the words. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { HideProfile } from "@/components/instructors/hide-profile";
import { ProfileForm } from "@/components/instructors/profile-form";
import { ProfilePhoto } from "@/components/instructors/profile-photo";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getMyProfile } from "@/lib/instructors";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/teaching/profile">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).instructors.mine, robots: { index: false } };
}

/** The status and the forms (request-time data). */
async function MyProfile({ params }: Props) {
  await connection();
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  await requireUser(lang, `/${lang}/teaching/profile`);
  const [t, result] = await Promise.all([getDictionary(lang), getMyProfile()]);
  const i = t.instructors;
  const profile = result.ok ? result.data : null;
  const text = { instructors: i, community: t.community, errors: t.errors };
  // Not an instructor, or the API is away.
  if (!profile && !result.ok && result.reason !== "missing") {
    return <p className="text-ink-muted">{i.unavailable}</p>;
  }
  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <Link href={`/${lang}/teaching`} className="text-accent text-sm font-semibold">
          {t.teaching.title}
        </Link>
        <h1 className="font-display text-4xl font-extrabold">{i.mine}</h1>
        <p className="text-ink-muted max-w-2xl">{i.mineBody}</p>
      </header>
      {profile && (
        <section className="border-stroke bg-surface flex flex-wrap items-center gap-x-5 gap-y-2 rounded-2xl border-2 p-5">
          <p className="flex-1 basis-60 font-semibold">
            {profile.published
              ? profile.waiting
                ? i.stateChanged
                : i.statePublished
              : profile.waiting
                ? i.stateWaiting
                : i.stateHidden}
          </p>
          {profile.published && (
            <>
              <Link
                href={`/${lang}/instructors/${profile.slug}`}
                className="text-accent font-semibold"
              >
                {i.see}
              </Link>
              <HideProfile t={text} />
            </>
          )}
        </section>
      )}
      {profile && (
        <ProfilePhoto
          profile={profile}
          name={lang === "ar" ? profile.text.name_ar : profile.text.name_en}
          t={text}
        />
      )}
      <ProfileForm text={profile?.text ?? null} t={text} />
    </div>
  );
}

export default function MyProfilePage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <MyProfile {...props} />
      </Suspense>
    </section>
  );
}
