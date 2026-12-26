/**
 * My learning (#129): the student's home after login.
 *
 * - "Next lecture": the soonest lecture across all groups, big, with a
 *   countdown and the Join button (enabled by the API when joining opens).
 * - One card per group: upcoming lectures (date, time, Join), past lectures
 *   (with a "Watch recording" link once the recording is uploaded, #163), and an
 *   "Add to calendar" (.ics) link; both with the files of the lecture (#424). What the
 *   instructors wrote to the group is on top (#433), then its homework (#456).
 * - One card per recorded course, with the progress and "Continue" (#15).
 * - Courses of a series sit together under its name, in order, with the
 *   progress of the whole series and the missing courses (#328).
 * - One card per class of a school or company, with its courses (#383).
 * - A card to review a finished course (#458).
 * - Certificates of completion, to print and to share (#425).
 * - Empty state with a way to the catalog.
 *
 * Everything is per-visitor, so it renders inside <Suspense>. While a lecture
 * is close, the page re-renders itself every 30 s so Join appears on time.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { PendingLaunchAlert } from "@/components/catalog/pending-launch-alert";
import { ExerciseList } from "@/components/exercises/exercise-list";
import { AutoRefresh } from "@/components/auto-refresh";
import { StatusBadge } from "@/components/catalog/status-badge";
import { CourseCard } from "@/components/learning/course-progress";
import { Downloads } from "@/components/learning/downloads";
import { Countdown } from "@/components/learning/countdown";
import { MissingCourse, SeriesHeader } from "@/components/learning/my-series";
import { StarIcon, TrophyIcon } from "@/components/icons";
import { HomeworkList } from "@/components/homework/homework-list";
import { GroupMessages } from "@/components/learning/group-messages";
import { JoinButton } from "@/components/learning/join-button";
import { RateLecture } from "@/components/learning/rate-lecture";
import { MyClasses } from "@/components/organisations/my-classes";
import { OrganisationNotices } from "@/components/organisations/notices";
import { ButtonLink, buttonClass } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatDate, formatDay, formatNumber, formatTime, interpolate } from "@/lib/format";
import { endsAt, type MyCohort, nextLecture, upcoming } from "@/lib/learning";
import { getMyCohorts, getMyCourses, getMySeries, requestTime } from "@/lib/learning";
import { canOwnAccount } from "@/lib/family-server";
import { getMyCertificates } from "@/lib/certificates";
import { getMyExercises } from "@/lib/exercises";
import { getMyHomework, type MyHomework } from "@/lib/homework";
import { getMyClasses } from "@/lib/organisations";
import { getMyPoints } from "@/lib/points";
import { getMyReviews } from "@/lib/reviews";
import { requireUser } from "@/lib/session";
import { publicApiUrl } from "@/lib/runtime-config";

/** Private page: titled, never indexed. */
export async function generateMetadata({
  params,
}: PageProps<"/[lang]/dashboard">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.learning.title, robots: { index: false } };
}

/** When a lecture is this close (or running), keep the page fresh. */
const REFRESH_WINDOW_MS = 2 * 60 * 60_000;

/** "Sunday, 24 January 2027 · 20:00" in the group's time zone. */
function when(startsAt: string, locale: Locale, tz: string) {
  return (
    <span className="flex flex-wrap gap-x-2">
      <bdi>{formatDate(startsAt, locale, tz)}</bdi>
      <span aria-hidden>·</span>
      <bdi>{formatTime(startsAt, locale, tz)}</bdi>
    </span>
  );
}

/** One group: its lectures split into upcoming and past. */
function CohortCard({
  cohort,
  homework,
  now,
  locale,
  t,
}: {
  cohort: MyCohort;
  homework: MyHomework[];
  now: number;
  locale: Locale;
  t: Dictionary;
}) {
  const ar = locale === "ar";
  const tz = cohort.timezone;
  const tzName = (t.timezones as Record<string, string>)[tz] ?? tz;
  const next = upcoming(cohort.sessions, now);
  const nextIds = new Set(next.map((s) => s.id));
  const past = cohort.sessions
    .filter((s) => !nextIds.has(s.id))
    .sort((a, b) => b.starts_at.localeCompare(a.starts_at));

  return (
    <article
      id={`group-${cohort.id}`}
      className="border-ink bg-surface scroll-mt-24 rounded-3xl border-2 p-6"
    >
      {/* Group name and calendar export. */}
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold">{ar ? cohort.name_ar : cohort.name_en}</h2>
          <p className="text-ink-muted text-xs">
            {interpolate(t.learning.timesIn, { tz: tzName })}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <a
            href={`${publicApiUrl()}/me/cohorts/${cohort.id}/calendar.ics`}
            className={buttonClass("pill", "h-9 px-3 text-sm")}
          >
            {t.learning.addToCalendar}
          </a>
          {/* The file is a copy of today's schedule; the address follows it (#457). */}
          <Link href={`/${locale}/settings#calendar`} className="text-accent text-sm font-semibold">
            {t.calendar.keep}
          </Link>
        </div>
      </header>

      {/* Called off (#465): why, and what happens with the money. */}
      {cohort.status === "cancelled" && (
        <div className="border-danger bg-danger/5 mt-5 flex flex-col gap-2 rounded-2xl border-2 p-4">
          <p className="font-semibold">{t.cancelGroup.mineTitle}</p>
          {cohort.cancel_reason && (
            <p dir="auto" className="whitespace-pre-line">
              {cohort.cancel_reason}
            </p>
          )}
          <p className="text-sm">{t.cancelGroup.mineBody}</p>
        </div>
      )}

      <GroupMessages messages={cohort.messages} locale={locale} timeZone={tz} t={t.groupMessages} />

      {/* Homework with where the student stands (#456). */}
      {homework.length > 0 && (
        <section className="mt-5">
          <h3 className="text-ink-muted text-sm font-semibold">{t.homework.title}</h3>
          <HomeworkList homework={homework} locale={locale} t={t.homework} />
        </section>
      )}

      {/* Upcoming lectures with Join. */}
      {next.length > 0 && (
        <section className="mt-5">
          <h3 className="text-ink-muted text-sm font-semibold">{t.learning.upcoming}</h3>
          <ol className="mt-2 flex flex-col gap-2">
            {next.map((s) => (
              <li
                key={s.id}
                className="border-stroke flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4"
              >
                <div className="flex items-center gap-3">
                  <span className="border-ink bg-accent font-display grid size-9 shrink-0 place-items-center rounded-lg border-2 text-sm font-bold text-white">
                    {formatNumber(s.position, locale)}
                  </span>
                  <div className="flex flex-col">
                    <span className="font-semibold">{ar ? s.title_ar : s.title_en}</span>
                    <span className="text-ink-muted text-sm">{when(s.starts_at, locale, tz)}</span>
                  </div>
                </div>
                <JoinButton session={s} locale={locale} t={t} />
                {s.files.length > 0 && (
                  <div className="w-full">
                    <Downloads compact of="lecture" files={s.files} locale={locale} t={t.learn} />
                  </div>
                )}
              </li>
            ))}
          </ol>
        </section>
      )}

      {/* Past lectures: watch the recording once it is uploaded (#163). */}
      {past.length > 0 && (
        <section className="mt-5">
          <h3 className="text-ink-muted text-sm font-semibold">{t.learning.past}</h3>
          <ol className="mt-2 flex flex-col gap-1">
            {past.map((s) => (
              <li
                key={s.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl px-2 py-2"
              >
                <span className="text-ink-muted text-sm">
                  {interpolate(t.learning.lecture, { n: formatNumber(s.position, locale) })} ·{" "}
                  {ar ? s.title_ar : s.title_en}
                </span>
                {s.status === "cancelled" ? (
                  <span className="text-ink-muted text-xs">{t.learning.cancelled}</span>
                ) : s.has_recording ? (
                  <ButtonLink href={`/${locale}/recordings/${s.id}`} variant="pill">
                    {t.learning.watchRecording}
                  </ButtonLink>
                ) : (
                  <StatusBadge status="soon" label={t.learning.recordingSoon} />
                )}
                {/* The student was there: how was it (#437)? */}
                {s.feedback && (
                  <RateLecture
                    sessionId={s.id}
                    lecture={ar ? s.title_ar : s.title_en}
                    feedback={s.feedback}
                    locale={locale}
                    timeZone={tz}
                    t={{ feedback: t.feedback, errors: t.errors }}
                  />
                )}
                {s.files.length > 0 && (
                  <div className="w-full">
                    <Downloads compact of="lecture" files={s.files} locale={locale} t={t.learn} />
                  </div>
                )}
              </li>
            ))}
          </ol>
        </section>
      )}
    </article>
  );
}

/** The page body (the visitor's own groups). */
async function Dashboard({ locale }: { locale: Locale }) {
  await connection();
  const user = await requireUser(locale, `/${locale}/dashboard`);
  const [t, result, recorded, series, exercises, points, mine, certificates, homework, reviews] =
    await Promise.all([
      getDictionary(locale),
      getMyCohorts(),
      getMyCourses(),
      getMySeries(),
      getMyExercises(),
      getMyPoints(),
      getMyClasses(),
      getMyCertificates(),
      getMyHomework(),
      getMyReviews(),
    ]);
  // A student of 18 can stop using a guardian's or school's account (#412).
  const canOwn = user.managed && (await canOwnAccount());
  const firstName = user.full_name.split(" ")[0] ?? user.full_name;
  const now = requestTime();

  const heading = (
    <header>
      <h1 className="font-display text-4xl font-extrabold">{t.learning.title}</h1>
      <p className="text-ink-muted mt-1">{interpolate(t.learning.welcome, { name: firstName })}</p>
      {isAvailable("community") && !user.managed && (
        <Link href={`/${locale}/community`} className="mt-2 inline-block font-semibold underline">
          {t.community.fromDashboard}
        </Link>
      )}
      {canOwn && (
        <Link
          href={`/${locale}/settings#own-account`}
          className="border-ink bg-surface mt-6 flex flex-col rounded-2xl border-2 p-4 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-0.5"
        >
          <span className="font-display text-lg font-bold">{t.learning.ownTitle}</span>
          <span className="text-ink-muted text-sm">{t.learning.ownBody}</span>
        </Link>
      )}
    </header>
  );

  if (!result.ok || !recorded.ok) {
    return (
      <div className="flex flex-col gap-8">
        {heading}
        <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
          <h2 className="font-display text-xl font-bold">{t.learning.unavailableTitle}</h2>
          <p className="text-ink-muted mt-2">{t.learning.unavailableBody}</p>
        </div>
      </div>
    );
  }

  const cohorts = result.data;
  const courses = recorded.data;

  // The courses a school opened to the visitor (#383).
  const classes = mine.ok ? mine.data : [];

  // Nothing booked yet: point to the catalog.
  if (cohorts.length + courses.length + classes.length + certificates.length === 0) {
    return (
      <div className="flex flex-col gap-8">
        {heading}
        <div className="border-ink bg-surface bg-grid-lines rounded-3xl border-2 p-10 text-center">
          <h2 className="font-display text-2xl font-bold">{t.learning.emptyTitle}</h2>
          <p className="text-ink-muted mx-auto mt-2 max-w-md">{t.learning.emptyBody}</p>
          <ButtonLink href={`/${locale}/courses`} className="mt-6">
            {t.learning.explore}
          </ButtonLink>
        </div>
      </div>
    );
  }

  // Courses of a series show there; the rest keep their own lists below.
  const inSeries = new Set(
    series.flatMap((x) => x.courses.flatMap((c) => (c.owned ? [c.id, ...c.cohort_ids] : []))),
  );
  const otherCohorts = cohorts.filter((c) => !inSeries.has(c.id));
  const otherCourses = courses.filter((c) => !inSeries.has(c.id));

  // Finished, and nothing written yet; children's courses are on the family page.
  const toReview = reviews.ok && reviews.data.some((r) => !r.review && !r.child_id);

  const todo = (exercises ?? []).filter((e) => e.open && !e.finished).slice(0, 3);
  const next = nextLecture(cohorts, now);
  const ar = locale === "ar";
  const soon = next && new Date(next.session.starts_at).getTime() - now < REFRESH_WINDOW_MS;

  return (
    <div className="flex flex-col gap-8">
      {heading}

      {/* The next lecture, front and centre. */}
      {next ? (
        <section
          className={cn(
            "border-ink rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)] md:p-8",
            next.session.join_available ? "bg-accent text-accent-ink" : "bg-surface bg-grid-lines",
          )}
        >
          <p className="text-sm font-semibold opacity-80">{t.learning.nextUp}</p>
          <h2 className="font-display mt-1 text-2xl font-extrabold md:text-3xl">
            {ar ? next.session.title_ar : next.session.title_en}
          </h2>
          <p className="mt-1 opacity-80">{ar ? next.cohort.name_ar : next.cohort.name_en}</p>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-col gap-1 text-sm">
              {when(next.session.starts_at, locale, next.cohort.timezone)}
              <Countdown
                startsAt={next.session.starts_at}
                endsAt={endsAt(next.session)}
                locale={locale}
                startsIn={t.learning.startsIn}
                liveNow={t.learning.liveNow}
              />
            </div>
            <JoinButton session={next.session} locale={locale} t={t} big />
          </div>
          {/* A plain link: only a full page load allows the camera there (#467). */}
          <a
            href={`/${locale}/device-check`}
            className="mt-4 inline-block text-sm font-semibold underline underline-offset-4"
          >
            {t.deviceCheck.link}
          </a>
        </section>
      ) : (
        cohorts.length > 0 && <p className="text-ink-muted">{t.learning.noNext}</p>
      )}
      {soon && <AutoRefresh seconds={30} />}

      {classes.length > 0 && <MyClasses classes={classes} locale={locale} t={t.organisation} />}

      {/* Points of students aged 9 to 17 (#377). */}
      {points && (
        <Link
          href={`/${locale}/points`}
          className="border-ink bg-surface flex items-center gap-4 rounded-2xl border-2 p-4 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-0.5"
        >
          <span className="border-ink bg-sun grid size-11 shrink-0 place-items-center rounded-lg border-2 text-[#00132f]">
            <TrophyIcon />
          </span>
          <span className="flex flex-col">
            <span className="font-display text-lg font-bold">
              {interpolate(t.points.card, { n: formatNumber(points.this_week, locale) })}
            </span>
            <span className="text-ink-muted text-sm">{t.points.cardBody}</span>
          </span>
        </Link>
      )}

      {/* A course ended: how was it (#458)? */}
      {toReview && (
        <Link
          href={`/${locale}/reviews`}
          className="border-ink bg-surface flex items-center gap-4 rounded-2xl border-2 p-4 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-0.5"
        >
          <span className="border-ink bg-sun grid size-11 shrink-0 place-items-center rounded-lg border-2 text-[#00132f]">
            <StarIcon />
          </span>
          <span className="flex flex-col">
            <span className="font-display text-lg font-bold">{t.reviews.askTitle}</span>
            <span className="text-ink-muted text-sm">{t.reviews.askBody}</span>
          </span>
        </Link>
      )}

      {/* Exercises to do now; the rest are one click away (#376). */}
      {exercises && exercises.length > 0 && (
        <section>
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="font-display text-2xl font-extrabold">{t.exercises.title}</h2>
            <Link href={`/${locale}/exercises`} className="text-accent font-semibold">
              {t.exercises.all}
            </Link>
          </div>
          {todo.length > 0 ? (
            <ExerciseList exercises={todo} locale={locale} t={t.exercises} showCourse />
          ) : (
            <p className="text-ink-muted">{t.exercises.nothingNow}</p>
          )}
        </section>
      )}

      {/* Each series: its courses in order, the missing ones included (#328). */}
      {series.map((x) => (
        <section key={x.id} aria-labelledby={`series-${x.id}`}>
          <SeriesHeader series={x} locale={locale} t={t.learning} />
          <ol className="mt-4 flex flex-col gap-4">
            {x.courses.map((c) => {
              const course = courses.find((r) => r.id === c.id);
              const groups = cohorts.filter((g) => c.cohort_ids.includes(g.id));
              const level = ar ? c.level_ar : c.level_en;
              return (
                <li key={c.id} className="flex flex-col gap-2">
                  {level && <p className="text-teal-ink text-sm font-semibold">{level}</p>}
                  {groups.map((g) => (
                    <CohortCard
                      key={g.id}
                      cohort={g}
                      homework={homework.filter((h) => h.cohort_id === g.id)}
                      now={now}
                      locale={locale}
                      t={t}
                    />
                  ))}
                  {course && <CourseCard course={course} locale={locale} t={t.learn} />}
                  {!c.owned && <MissingCourse course={c} locale={locale} t={t.learning} />}
                </li>
              );
            })}
          </ol>
        </section>
      ))}

      {/* Every other group the student is in. */}
      {otherCohorts.length > 0 && (
        <div className="flex flex-col gap-6">
          {otherCohorts.map((c) => (
            <CohortCard
              key={c.id}
              cohort={c}
              homework={homework.filter((h) => h.cohort_id === c.id)}
              now={now}
              locale={locale}
              t={t}
            />
          ))}
        </div>
      )}

      {/* Recorded courses: watch at any time, continue where you stopped (#15). */}
      {otherCourses.length > 0 && (
        <section>
          <h2 className="font-display text-2xl font-extrabold">{t.learn.recorded}</h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {otherCourses.map((c) => (
              <CourseCard key={c.id} course={c} locale={locale} t={t.learn} />
            ))}
          </div>
        </section>
      )}

      {/* Certificates stay here after the course ends (#425). */}
      {certificates.length > 0 && (
        <section id="certificates" className="scroll-mt-24">
          <h2 className="font-display text-2xl font-extrabold">{t.certificate.mine}</h2>
          <ul className="mt-4 grid gap-4 sm:grid-cols-2">
            {certificates.map((c) => (
              <li key={c.id}>
                <Link
                  href={`/${locale}/certificates/${c.id}`}
                  className="border-ink bg-surface flex h-full flex-col rounded-2xl border-2 p-5 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-0.5"
                >
                  <span className="font-display text-lg font-bold">
                    {ar ? c.course_title_ar : c.course_title_en}
                  </span>
                  <span className="text-ink-muted text-sm">
                    {t.certificate.title} · {formatDay(c.issued_at, locale)}
                  </span>
                  <span className="text-accent mt-3 text-sm font-semibold">
                    {t.certificate.open}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

/** What the note about a launch alert needs, and nothing else of the dictionary. */
async function pendingTexts(locale: Locale) {
  const t = await getDictionary(locale);
  return {
    onNamed: t.launch.onNamed,
    names: {
      live: t.products.liveCourses.name,
      workshop: t.products.workshops.name,
      recorded: t.products.recordedCourses.name,
      labs: t.products.labs.name,
    },
  };
}

export default async function DashboardPage({ params }: PageProps<"/[lang]/dashboard">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-12">
      {/* Asked for before signing up: settled on the first page after it (#454). */}
      <PendingLaunchAlert t={await pendingTexts(lang)} />
      {/* Its own boundary: the lectures don't wait for it (#382). */}
      <Suspense fallback={null}>
        <OrganisationNotices locale={lang} t={await getDictionary(lang)} />
      </Suspense>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Dashboard locale={lang} />
      </Suspense>
    </section>
  );
}
