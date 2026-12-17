/**
 * API access from Server Components.
 *
 * - `publicApi`: anonymous calls (catalog pages); safe to cache.
 * - `userApi()`: forwards the visitor's cookies so the API sees who they are.
 *   Reading cookies makes rendering dynamic, so call it inside <Suspense>.
 * Server-side calls use API_INTERNAL_URL (in-cluster address) when set.
 */
import "server-only";

import createClient from "openapi-fetch";
import { cookies } from "next/headers";

import { internalApiUrl } from "@/lib/runtime-config";

import type { paths } from "./schema";

// Read when the server starts, from its runtime environment (#58).
const baseUrl = internalApiUrl();

/** Anonymous client for public data. */
export const publicApi = createClient<paths>({ baseUrl });

/** Client that acts as the current visitor (forwards their cookies). */
export async function userApi() {
  const jar = await cookies();
  const cookieHeader = jar
    .getAll()
    .map((c) => `${c.name}=${encodeURIComponent(c.value)}`)
    .join("; ");
  return createClient<paths>({ baseUrl, headers: { cookie: cookieHeader } });
}
