/**
 * Structured data (schema.org) for search engines (#443): who Edurima is, where
 * a page sits, and each course with its groups, prices and dates. Built from
 * the same data as the page, so both always say the same.
 */
import type { Locale } from "@/i18n/config";
import { SOCIALS } from "@/config/socials";
import { bookingState } from "@/lib/booking";
import type {
  CohortDetail,
  CohortSummary,
  RecordedCourseDetail,
  SeriesDetail,
  YoungCourseDetail,
} from "@/lib/catalog";
import { plainAmount, utcToZoned } from "@/lib/format";
import type { Instructor, InstructorCard } from "@/lib/instructors";
import type { CourseReviews } from "@/lib/reviews";

/** One schema.org object; `undefined` values disappear when it is written out. */
export type Schema = Record<string, unknown>;

/** Where the page is: the site's public address, the page's path and its language. */
export type Place = { site: string; path: string; locale: Locale };

const CONTEXT = "https://schema.org";

/**
 * JSON that is safe inside a <script> element. Admins write titles and
 * descriptions: "</script>" in one of them must stay text.
 */
export function toScriptJson(data: Schema): string {
  return JSON.stringify(data)
    .replaceAll("<", "\\u003c")
    .replaceAll(">", "\\u003e")
    .replaceAll("&", "\\u0026")
    .replaceAll("\u2028", "\\u2028")
    .replaceAll("\u2029", "\\u2029");
}

/** Full address of a path in the page's language. */
const address = ({ site, locale }: Place, path: string) => `${site}/${locale}${path}`;

/** The academy, as named on every course. */
function provider(site: string): Schema {
  return { "@type": "Organization", "@id": `${site}/#organization`, name: "Edurima", url: site };
}

/** The academy itself, on the home page. */
export function organization(site: string, description: string): Schema {
  return {
    "@context": CONTEXT,
    ...provider(site),
    alternateName: "إديوريما",
    description,
    logo: `${site}/brand/email-mark.png`,
    sameAs: SOCIALS.map((s) => s.href),
  };
}

/** The way to a page: "Edurima › Courses › Kubernetes". The last step is the page itself. */
export function breadcrumbs(place: Place, steps: { name: string; path: string }[]): Schema {
  return {
    "@context": CONTEXT,
    "@type": "BreadcrumbList",
    itemListElement: steps.map((step, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: step.name,
      item: address(place, step.path),
    })),
  };
}

type Money = { egp_minor: number; usd_minor: number };

/** Whether a group can be booked now, in schema.org's words. */
function availability(group: Parameters<typeof bookingState>[0]): string {
  const state = bookingState(group);
  if (state === "open") return `${CONTEXT}/InStock`;
  return `${CONTEXT}/${state === "full" ? "SoldOut" : "OutOfStock"}`;
}

/** Both prices of the page, as two offers. */
function offers(
  price: Money,
  url: string,
  available?: string,
  /** End of an early price (#485), so nobody finds the old one afterwards. */
  early?: { until: string } | null,
): Schema[] {
  return (
    [
      ["EGP", price.egp_minor],
      ["USD", price.usd_minor],
    ] as const
  ).map(([currency, minor]) => ({
    "@type": "Offer",
    category: minor > 0 ? "Paid" : "Free",
    price: plainAmount(minor),
    priceCurrency: currency,
    availability: available,
    priceValidUntil: early?.until,
    url,
  }));
}

/** A length of time as ISO 8601: 90 minutes -> "PT1H30M". */
export function isoDuration(minutes: number): string {
  const whole = Math.round(minutes);
  const hours = Math.floor(whole / 60);
  const rest = whole % 60;
  return `PT${hours ? `${hours}H` : ""}${rest || !hours ? `${rest}M` : ""}`;
}

/** "ar" and "en"; courses taught in both have no single language. */
const language = (code: string) => (code === "ar" || code === "en" ? code : ["ar", "en"]);

/** One group of a course: online, from its start date. */
function groupInstance(place: Place, g: CohortSummary, price: Money | null): Schema {
  const url = address(place, `/courses/live/${g.slug}`);
  return {
    "@type": "CourseInstance",
    name: place.locale === "ar" ? g.name_ar : g.name_en,
    url,
    courseMode: "Online",
    startDate: g.starts_on,
    inLanguage: language(g.teaching_language),
    offers: price ? offers(price, url, availability(g), g.early) : undefined,
  };
}

/** What every kind of course says about itself. */
function course(
  place: Place,
  c: { title_ar: string; title_en: string; summary_ar: string; summary_en: string },
): Schema {
  const ar = place.locale === "ar";
  const url = address(place, place.path);
  return {
    "@context": CONTEXT,
    "@type": "Course",
    name: ar ? c.title_ar : c.title_en,
    description: ar ? c.summary_ar : c.summary_en,
    url,
    image: `${address(place, "/share")}${place.path}.png`,
    provider: provider(place.site),
  };
}

/** How many reviews are named one by one; the average counts all of them. */
const NAMED_REVIEWS = 10;

/**
 * The rating of a course, to add to any of the courses below (#458). Nothing
 * before the page itself shows an average.
 */
export function ratings(reviews: CourseReviews | null): Schema {
  if (!reviews || reviews.average === null) return {};
  return {
    aggregateRating: {
      "@type": "AggregateRating",
      ratingValue: reviews.average,
      reviewCount: reviews.published,
      bestRating: 5,
      worstRating: 1,
    },
    // schema.org wants an author: reviews without a name only count in the average.
    review: reviews.reviews
      .filter((r) => r.name)
      .slice(0, NAMED_REVIEWS)
      .map((r) => ({
        "@type": "Review",
        author: { "@type": "Person", name: r.name },
        reviewBody: r.text,
        reviewRating: { "@type": "Rating", ratingValue: r.rating, bestRating: 5, worstRating: 1 },
      })),
  };
}

/** A live course or workshop: the page of one group, with its lectures. */
export function liveCourse(
  place: Place,
  c: CohortDetail,
  instructors: InstructorCard[] = [],
): Schema {
  const url = address(place, place.path);
  const minutes = c.sessions.reduce((sum, s) => sum + s.duration_minutes, 0);
  const last = c.sessions.at(-1);
  return {
    ...course(place, { ...c, title_ar: c.course_title_ar, title_en: c.course_title_en }),
    inLanguage: language(c.teaching_language),
    offers: offers(c.price, url, availability(c), c.early),
    hasCourseInstance: [
      {
        ...groupInstance(place, c, c.price),
        // The day of the last lecture, where the group is.
        endDate: last && utcToZoned(last.starts_at, c.timezone).date,
        courseWorkload: minutes > 0 ? isoDuration(minutes) : undefined,
        // Those with a published profile (#466).
        instructor: instructors.length
          ? instructors.map((x) => personOf({ ...place, path: `/instructors/${x.slug}` }, x))
          : undefined,
      },
    ],
  };
}

/** A person, by the address of their page. */
function personOf(place: Place, x: InstructorCard): Schema {
  const ar = place.locale === "ar";
  return {
    "@type": "Person",
    "@id": address(place, place.path),
    name: ar ? x.name_ar : x.name_en,
    description: ar ? x.headline_ar : x.headline_en,
    url: address(place, place.path),
  };
}

/** The page of an instructor (#466). No photo: its address expires within minutes. */
export function person(place: Place, x: Instructor): Schema {
  return {
    "@context": CONTEXT,
    ...personOf(place, x),
    sameAs: x.links.length ? x.links.map((link) => link.url) : undefined,
    worksFor: provider(place.site),
  };
}

/** Length of recorded lessons, when every lesson's length is known. */
function recordedInstance(lessonSeconds: number | null, teachingLanguage: string): Schema {
  return {
    "@type": "CourseInstance",
    courseMode: "Online",
    inLanguage: language(teachingLanguage),
    courseWorkload: lessonSeconds ? isoDuration(lessonSeconds / 60) : undefined,
  };
}

/** A recorded course: no groups, start any time. */
export function recordedCourse(
  place: Place,
  c: RecordedCourseDetail,
  lessonSeconds: number | null,
): Schema {
  return {
    ...course(place, c),
    inLanguage: language(c.teaching_language),
    offers: offers(
      { egp_minor: c.price_egp_minor, usd_minor: c.price_usd_minor },
      address(place, place.path),
      `${CONTEXT}/InStock`,
    ),
    hasCourseInstance: [recordedInstance(lessonSeconds, c.teaching_language)],
  };
}

/** A course for ages 9 to 17: live with groups, or recorded. */
export function youngCourse(
  place: Place,
  c: YoungCourseDetail,
  lessonSeconds: number | null,
): Schema {
  // Before the price is set the page says "announced later": then there is no offer.
  const price = c.price.egp_minor > 0 ? c.price : null;
  const recorded = c.kind === "recorded";
  const instances = recorded
    ? [recordedInstance(lessonSeconds, c.teaching_language)]
    : c.groups.map((g) => groupInstance(place, g, price && g.price));
  return {
    ...course(place, c),
    inLanguage: language(c.teaching_language),
    typicalAgeRange: `${c.age_min}-${c.age_max}`,
    offers: price ? offers(price, address(place, place.path), undefined, c.early) : undefined,
    hasCourseInstance: instances.length > 0 ? instances : undefined,
  };
}

/** A series: one price for several courses, each named as a part. */
export function seriesCourse(place: Place, s: SeriesDetail): Schema {
  return {
    ...course(place, s),
    offers: offers(
      s.price,
      address(place, place.path),
      `${CONTEXT}/${s.available ? "InStock" : "OutOfStock"}`,
    ),
    hasPart: s.courses.map((c) => ({
      "@type": "Course",
      name: place.locale === "ar" ? c.title_ar : c.title_en,
      description: place.locale === "ar" ? c.summary_ar : c.summary_en,
      provider: provider(place.site),
    })),
  };
}
