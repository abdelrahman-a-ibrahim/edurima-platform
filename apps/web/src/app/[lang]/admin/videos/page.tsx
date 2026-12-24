/**
 * Admin video library (#13): upload an MP4 and see it become a stream.
 * Lessons of recorded courses pick their videos from here (#14).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { VideoActions, VideoRefresh } from "@/components/admin/video-actions";
import { VideoUpload } from "@/components/admin/video-upload";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { type AdminVideo, listVideos } from "@/lib/admin";
import { cn } from "@/lib/cn";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

const PAGE_SIZE = 50;
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/videos">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminVideos.title };
}

/** One video: title, how far it got, and what can be done with it. */
function VideoCard({ video, locale, t }: { video: AdminVideo; locale: Locale; t: Dictionary }) {
  const a = t.adminVideos;
  const facts = [
    video.duration_seconds &&
      interpolate(a.minutes, {
        n: formatNumber(Math.max(1, Math.round(video.duration_seconds / 60)), locale),
      }),
    video.qualities.length > 0 &&
      interpolate(a.qualities, { list: video.qualities.map((h) => `${h}p`).join(" / ") }),
  ].filter(Boolean);
  return (
    <li className="border-stroke bg-surface flex flex-col gap-3 rounded-2xl border-2 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-semibold">
            <bdi>{video.title}</bdi>
          </p>
          <time dateTime={video.created_at} className="text-ink-muted text-sm">
            {formatDateTime(video.created_at, locale, "Africa/Cairo")}
          </time>
        </div>
        <span
          className={cn(
            "rounded-full border-2 px-3 py-1 text-sm font-semibold",
            video.status === "ready" && "border-teal",
            video.status === "failed" && "border-danger text-danger",
            !["ready", "failed"].includes(video.status) && "border-stroke text-ink-muted",
          )}
        >
          {a.status[video.status]}
        </span>
      </div>
      {facts.length > 0 && <p className="text-ink-muted text-sm">{facts.join(" · ")}</p>}
      {video.error && (
        <p className="text-danger text-sm">
          {a.errors[video.error as keyof typeof a.errors] ?? a.errors.internal}
        </p>
      )}
      <VideoActions
        id={video.id}
        canRetry={video.status === "failed" && video.error !== "incomplete_upload"}
        canPlay={video.status === "ready"}
        t={{ adminVideos: a, errors: t.errors, player: t.player }}
      />
    </li>
  );
}

/** The list and paging (request-time data). */
async function Library({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: PageProps<"/[lang]/admin/videos">["searchParams"];
}) {
  await connection();
  const query = await searchParams;
  // A malformed cursor would only be rejected by the API: drop it instead.
  const before = UUID.test(String(query.before ?? "")) ? String(query.before) : undefined;
  const [t, result] = await Promise.all([
    getDictionary(locale),
    listVideos({ before, limit: PAGE_SIZE }),
  ]);
  const a = t.adminVideos;
  if (!result.ok) return <p className="text-ink-muted mt-8">{a.unavailable}</p>;
  if (result.data.length === 0) {
    return (
      <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
        {a.empty}
      </p>
    );
  }
  return (
    <>
      {result.data.some((v) => v.status === "uploaded" || v.status === "processing") && (
        <VideoRefresh />
      )}
      <ul className="mt-6 flex flex-col gap-4">
        {result.data.map((video) => (
          <VideoCard key={video.id} video={video} locale={locale} t={t} />
        ))}
      </ul>
      {result.data.length === PAGE_SIZE && (
        <Link
          href={`/${locale}/admin/videos?before=${result.data.at(-1)!.id}`}
          className="mt-6 inline-block text-sm font-semibold underline"
        >
          {a.older}
        </Link>
      )}
    </>
  );
}

export default async function AdminVideosPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/videos">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminVideos.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminVideos.body}</p>
      <VideoUpload locale={lang} t={t.adminVideos} />
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Library locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
