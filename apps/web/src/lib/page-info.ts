/**
 * What every public page is called, described and pictured as (#443).
 *
 * One place answers for a page's <title>, its search description, the texts of
 * a shared link and the words on its picture, so they can't differ.
 */
import "server-only";

import type { Metadata } from "next";

import { agesText } from "@/components/nextgen/ages";
import { isAvailable } from "@/config/features";
import { audienceOf } from "@/config/institutions";
import { AGE_GROUPS, groupPage, SECONDARY } from "@/config/nextgen";
import { getLegalDoc, isLegalDoc } from "@/content/legal";
import type { Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { bookingState } from "@/lib/booking";
import {
  type CohortSummary,
  getCohort,
  getGame,
  getRecordedCourse,
  getSeries,
  getYoungCourse,
} from "@/lib/catalog";
import { formatDate, formatDay, formatNumber, interpolate } from "@/lib/format";
import { getInstructor } from "@/lib/instructors";
import { siteUrl } from "@/lib/runtime-config";

export type PageInfo = {
  title: string;
  description: string;
  /** The title already names Edurima: don't add it again. */
  absolute?: boolean;
  /** Words on the picture, where they differ from the title. */
  picture?: { title?: string; badge?: string; detail?: string };
};

/** "Starts Sunday, 24 January 2027", unless the group already started. */
function startLine(
  group: Pick<
    CohortSummary,
    "status" | "seats_left" | "booking_closes_at" | "starts_on" | "timezone"
  >,
  locale: Locale,
  t: Dictionary,
): string | undefined {
  const state = bookingState(group);
  if (state !== "open" && state !== "full") return undefined;
  return `${t.cohort.startsOn} ${formatDate(group.starts_on, locale, group.timezone)}`;
}

/** Pages whose texts are in the dictionary. */
function fixedPage(path: string, locale: Locale, t: Dictionary): PageInfo | null {
  const brand = t.brand.name;
  const product = (key: "recordedCourses" | "workshops" | "labs"): PageInfo => ({
    title: t.products[key].name,
    description: t.products[key].body,
  });
  switch (path) {
    case "":
      return {
        title: t.meta.title,
        description: t.meta.description,
        absolute: true,
        // The headline of the home page itself.
        picture: { title: `${t.home.titleBefore} ${t.home.titleHighlight} ${t.home.titleAfter}` },
      };
    case "/courses":
      return { title: t.courses.title, description: t.courses.body };
    case "/courses/recorded":
      return product("recordedCourses");
    case "/courses/workshops":
      return product("workshops");
    case "/labs":
      return product("labs");
    case "/nextgen":
      return {
        title: t.nextgen.name,
        description: t.nextgen.body,
        picture: {
          title: `${t.nextgen.titleBefore} ${t.nextgen.titleHighlight} ${t.nextgen.titleAfter}`,
          badge: t.nextgen.name,
        },
      };
    case "/nextgen/games":
      return {
        title: t.games.title,
        description: t.games.body,
        picture: { badge: t.nextgen.name, detail: t.games.body },
      };
    case "/institutions":
      return { title: t.institutions.title, description: t.institutions.metaBody };
    case "/institutions/curriculum":
      return { title: t.curriculum.title, description: t.curriculum.body };
    case "/teach-with-us":
      return { title: t.teach.title, description: t.teach.metaBody };
    case "/help":
      return { title: t.help.title, description: t.help.body, picture: { detail: t.help.body } };
    case "/login":
      return { title: t.nav.login, description: t.auth.sideBody, picture: { badge: brand } };
    case "/signup":
      return { title: t.auth.signupTitle, description: t.auth.sideBody };
    case "/verify":
      return { title: t.certificate.checkTitle, description: t.certificate.checkBody };
  }

  // One page per age group, audience and legal text.
  const [section, slug = "", ...rest] = path.slice(1).split("/");
  if (rest.length > 0) return null;
  if (section === "nextgen") {
    const page = groupPage(slug);
    if (!page) return null;
    const group = AGE_GROUPS.find((g) => g.slug === page);
    const name = group ? agesText(group.min, group.max, locale, t) : t.nextgen.secondaryName;
    return {
      title: `${name} · ${t.nextgen.subjectsShort}`,
      description: page === SECONDARY ? t.nextgen.secondaryIntro : t.nextgen.groups[page].intro,
      picture: { title: name, badge: t.nextgen.name, detail: t.nextgen.subjectsShort },
    };
  }
  if (section === "institutions") {
    const audience = audienceOf(slug);
    if (!audience) return null;
    const a = t.institutions.audiences[audience.slug];
    return { title: a.title, description: a.body };
  }
  if (section === "legal" && isLegalDoc(slug)) {
    const doc = getLegalDoc(locale, slug);
    return { title: doc.title, description: doc.summary };
  }
  return null;
}

/** The page of an instructor (#466); null while the profile isn't published. */
async function instructorPage(slug: string, ar: boolean, t: Dictionary): Promise<PageInfo | null> {
  const result = await getInstructor(slug);
  if (!result.ok) return null;
  const x = result.data;
  return {
    title: ar ? x.name_ar : x.name_en,
    description: ar ? x.headline_ar : x.headline_en,
    picture: { badge: t.instructors.one },
  };
}

/** Pages of one course, series or game: their texts come from the API. */
async function itemPage(path: string, locale: Locale, t: Dictionary): Promise<PageInfo | null> {
  const ar = locale === "ar";
  const [section, kind, slug, ...rest] = path.slice(1).split("/");
  if (section === "instructors" && kind && !slug) return instructorPage(kind, ar, t);
  if (!slug || rest.length > 0) return null;

  switch (`${section}/${kind}`) {
    case "courses/live": {
      const result = await getCohort(slug);
      if (!result.ok) return null;
      const c = result.data;
      const label = c.kind === "workshop" ? t.cohort.kindWorkshop : t.cohort.liveCourse;
      const title = ar ? c.course_title_ar : c.course_title_en;
      return {
        // A course has a page per group: the date tells them apart in a list of results.
        title: `${title} · ${formatDay(c.starts_on, locale)}`,
        description: ar ? c.summary_ar : c.summary_en,
        picture: {
          title,
          badge: c.audience === "young" ? t.nextgen.name : label,
          detail: startLine(c, locale, t),
        },
      };
    }
    case "courses/recorded": {
      if (!isAvailable("recordedCourses")) return null;
      const result = await getRecordedCourse(slug);
      if (!result.ok) return null;
      const c = result.data;
      return {
        title: ar ? c.title_ar : c.title_en,
        description: ar ? c.summary_ar : c.summary_en,
        picture: {
          badge: t.recordedCourse.badge,
          detail: interpolate(t.recordedCourse.lessons, {
            n: formatNumber(c.lesson_count, locale),
          }),
        },
      };
    }
    case "courses/series": {
      if (!isAvailable("series")) return null;
      const result = await getSeries(slug);
      if (!result.ok) return null;
      const s = result.data;
      return {
        title: ar ? s.title_ar : s.title_en,
        description: ar ? s.summary_ar : s.summary_en,
        picture: {
          badge: t.series.badge,
          detail: interpolate(t.series.courses, { n: formatNumber(s.course_count, locale) }),
        },
      };
    }
    case "nextgen/courses": {
      const result = await getYoungCourse(slug);
      if (!result.ok) return null;
      const c = result.data;
      const open = c.groups.find((g) => bookingState(g) === "open");
      const ages = agesText(c.age_min, c.age_max, locale, t);
      const start = open && startLine(open, locale, t);
      return {
        title: ar ? c.title_ar : c.title_en,
        description: ar ? c.summary_ar : c.summary_en,
        picture: { badge: t.nextgen.name, detail: start ? `${ages} · ${start}` : ages },
      };
    }
    case "nextgen/games": {
      const result = await getGame(slug);
      if (!result.ok) return null;
      const g = result.data;
      return {
        title: ar ? g.title_ar : g.title_en,
        description: ar ? g.summary_ar : g.summary_en,
        picture: {
          badge: t.games.title,
          detail: agesText(g.age_min, g.age_max, locale, t),
        },
      };
    }
  }
  return null;
}

/** Texts of the public page at `path` ("/courses"), or null if there is none. */
export async function pageInfo(path: string, locale: Locale): Promise<PageInfo | null> {
  const t = await getDictionary(locale);
  return fixedPage(path, locale, t) ?? (await itemPage(path, locale, t));
}

/** Address of a page's picture: the page's own address inside /share, as a .png. */
export function pictureUrl(path: string, locale: Locale): string {
  return `${siteUrl()}/${locale}/share${path || "/home"}.png`;
}

/** The page whose picture is at /share/<parts>, or null for any other file. */
export function pictureOf(parts: string[]): string | null {
  const file = `/${parts.join("/")}`;
  if (!file.endsWith(".png")) return null;
  const path = file.slice(0, -".png".length);
  return path === "/home" ? "" : path;
}

/** Everything the <head> says about the public page at `path`. */
export async function pageMetadata(path: string, locale: Locale): Promise<Metadata> {
  const info = await pageInfo(path, locale);
  // Missing, or the API can't be reached: the layout's general texts stay.
  if (!info) return {};
  const { title, description } = info;
  const t = await getDictionary(locale);
  const picture = { url: pictureUrl(path, locale), width: 1200, height: 630, alt: title };
  return {
    title: info.absolute ? { absolute: title } : title,
    description,
    alternates: {
      canonical: `/${locale}${path}`,
      languages: { ar: `/ar${path}`, en: `/en${path}` },
    },
    openGraph: {
      type: "website",
      siteName: t.brand.name,
      locale: locale === "ar" ? "ar_EG" : "en_US",
      url: `/${locale}${path}`,
      title,
      description,
      images: [picture],
    },
    // The large picture, not a small square next to the text.
    twitter: { card: "summary_large_image", title, description, images: [picture] },
  };
}
