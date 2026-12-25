/** Small rules shared by the community pages (#360); no server or browser code. */

import { PROOF_TYPES } from "./payment-proof";

export const MAX_IMAGES = 4;
/** Same limit as the API's COMMUNITY_IMAGE_MAX_BYTES default. */
export const IMAGE_MAX_BYTES = 8 * 1024 ** 2;
export const IMAGE_TYPES = PROOF_TYPES;

export const VIEWS = ["all", "unanswered", "mine"] as const;
export type View = (typeof VIEWS)[number];

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

/** What the address of the feed says. Anything malformed is dropped. */
export type FeedQuery = { space?: string; view: View; q: string; cursor?: string };

type Raw = Record<string, string | string[] | undefined>;

/** Whether this looks like an id, so a mistyped address is a 404 and not an API error. */
export function isId(value: string): boolean {
  return UUID.test(value);
}

/** Read the feed's query string. */
export function feedQuery(raw: Raw): FeedQuery {
  const one = (name: string) => (typeof raw[name] === "string" ? raw[name] : "");
  const view = one("view");
  return {
    space: isId(one("space")) ? one("space") : undefined,
    view: (VIEWS as readonly string[]).includes(view) ? (view as View) : "all",
    q: one("q").trim().slice(0, 100),
    cursor: /^[\w-]{1,200}$/.test(one("cursor")) ? one("cursor") : undefined,
  };
}

/** The feed's address for a query; a new filter always starts at the first page. */
export function feedHref(locale: string, query: Partial<FeedQuery>): string {
  const params = new URLSearchParams();
  if (query.space) params.set("space", query.space);
  if (query.view && query.view !== "all") params.set("view", query.view);
  if (query.q) params.set("q", query.q);
  if (query.cursor) params.set("cursor", query.cursor);
  const text = params.toString();
  return `/${locale}/community${text ? `?${text}` : ""}`;
}

const STEPS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 365 * 86_400],
  ["month", 30 * 86_400],
  ["week", 7 * 86_400],
  ["day", 86_400],
  ["hour", 3_600],
  ["minute", 60],
];

/** "3 hours ago", in the page's language and digits. */
export function ago(iso: string, now: number, locale: string): string {
  const seconds = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  const format = new Intl.RelativeTimeFormat(locale === "ar" ? "ar-EG" : "en-GB", {
    numeric: "auto",
  });
  for (const [unit, size] of STEPS) {
    if (seconds >= size) return format.format(-Math.floor(seconds / size), unit);
  }
  return format.format(0, "minute");
}

/** What is wrong with an image, or null when it can be uploaded. */
export function imageProblem(file: { type: string; size: number }): "type" | "size" | null {
  if (!(IMAGE_TYPES as readonly string[]).includes(file.type) || file.size === 0) return "type";
  return file.size > IMAGE_MAX_BYTES ? "size" : null;
}

/** Comments with their replies underneath, both oldest first. */
export function threads<T extends { id: string; parent_id: string | null }>(
  comments: T[],
): { comment: T; replies: T[] }[] {
  const top = comments.filter((c) => c.parent_id === null);
  return top.map((comment) => ({
    comment,
    replies: comments.filter((c) => c.parent_id === comment.id),
  }));
}
