/**
 * Cohort grid for one catalog tab (live courses or workshops).
 *
 * Reads the list from the API at request time, so it belongs inside <Suspense>
 * (with <CohortListSkeleton/> as the fallback). Shows an "API unavailable"
 * message and a per-kind empty state instead of a blank page.
 */
import { connection } from "next/server";

import { CohortCard } from "@/components/catalog/cohort-card";
import { LaunchAlert } from "@/components/catalog/launch-alert";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { type CohortKind, listCohorts } from "@/lib/catalog";

/** The cohort grid (request-time data). */
export async function CohortList({
  kind,
  locale,
  t,
}: {
  kind: CohortKind;
  locale: Locale;
  t: Dictionary;
}) {
  await connection();
  const result = await listCohorts(kind);

  // API down: say so plainly instead of showing an empty catalogue.
  if (!result.ok) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h2 className="font-display text-xl font-bold">{t.cohort.unavailableTitle}</h2>
        <p className="text-ink-muted mt-2">{t.cohort.unavailableBody}</p>
      </div>
    );
  }

  // Nothing published of this kind yet: offer one email when it opens.
  if (result.data.length === 0) {
    const empty =
      kind === "workshop"
        ? { title: t.courses.workshopsEmptyTitle, body: t.courses.workshopsEmptyBody }
        : { title: t.courses.liveEmptyTitle, body: t.courses.liveEmptyBody };
    return (
      <div className="border-ink bg-surface flex flex-col items-start gap-4 rounded-3xl border-2 p-8 shadow-[var(--shadow-chunky)]">
        <h2 className="font-display text-2xl font-bold">{empty.title}</h2>
        <p className="text-ink-muted max-w-xl">{empty.body}</p>
        <LaunchAlert
          product={kind}
          path={`/${locale}/courses${kind === "workshop" ? "/workshops" : ""}`}
          locale={locale}
          t={{ launch: t.launch, errors: t.errors }}
        />
      </div>
    );
  }

  return (
    <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
      {result.data.map((cohort) => (
        <CohortCard key={cohort.slug} cohort={cohort} locale={locale} t={t} />
      ))}
    </div>
  );
}

/** Placeholder cards while the list loads. */
export function CohortListSkeleton() {
  return (
    <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3" aria-hidden="true">
      {[0, 1, 2].map((n) => (
        <div
          key={n}
          className="border-stroke bg-surface-2 h-80 animate-pulse rounded-2xl border-2"
        />
      ))}
    </div>
  );
}
