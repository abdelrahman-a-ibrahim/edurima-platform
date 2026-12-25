/**
 * Community data for Server Components (#360). Forwards the visitor's cookies, so
 * call inside <Suspense>; the API decides which spaces and posts exist for them.
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";
import type { Loaded } from "./catalog";
import type { FeedQuery } from "./community-view";

export type Space = components["schemas"]["SpaceOut"];
export type PostSummary = components["schemas"]["PostSummaryOut"];
export type Post = components["schemas"]["PostOut"];
export type Comment = components["schemas"]["CommentOut"];
export type PostImage = components["schemas"]["ImageOut"];
export type Notice = components["schemas"]["NoticeOut"];
export type Me = components["schemas"]["MeOut"];
export type Feed = components["schemas"]["FeedOut"];

/** Turn an API answer into data, "missing" (also for what isn't theirs), or "unavailable". */
async function load<T>(
  call: (client: Awaited<ReturnType<typeof userApi>>) => Promise<{ data?: T; response: Response }>,
): Promise<Loaded<T>> {
  try {
    const { data, response } = await call(await userApi());
    // 403: the account belongs to someone under 18, who has no community (#375).
    if (response.status === 404 || response.status === 403) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** The spaces the visitor sees; "missing" only when they are under 18 and have none (#375). */
export function getSpaces(): Promise<Loaded<Space[]>> {
  return load((c) => c.GET("/community/spaces"));
}

/** Suspension, unread notices and settings. */
export function getMe(): Promise<Loaded<Me>> {
  return load((c) => c.GET("/community/me"));
}

/** One page of posts. */
export function getFeed({ space, view, q, cursor }: FeedQuery): Promise<Loaded<Feed>> {
  const query = {
    view,
    ...(space && { space_id: space }),
    ...(q && { q }),
    ...(cursor && { cursor }),
  };
  return load((c) => c.GET("/community/posts", { params: { query } }));
}

/** One post with its comments. */
export function getPost(id: string): Promise<Loaded<Post>> {
  return load((c) => c.GET("/community/posts/{post_id}", { params: { path: { post_id: id } } }));
}

/** The latest comments, replies and accepted answers for the visitor. */
export function getNotices(): Promise<Loaded<Notice[]>> {
  return load((c) => c.GET("/community/notices"));
}
