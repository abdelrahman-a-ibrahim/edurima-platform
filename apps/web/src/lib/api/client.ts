/**
 * Typed API client for the browser.
 *
 * Types come from the API's OpenAPI schema (`pnpm gen:api` regenerates
 * `schema.d.ts`; CI fails if it is stale), so calling a removed endpoint or
 * sending a wrong body is a build error.
 *
 * - Cookies are sent with every request (`credentials: "include"`).
 * - State-changing requests carry the CSRF header copied from the `edurima_csrf` cookie.
 * - `withRefresh` retries a call once after silently refreshing an expired session.
 */
import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "./schema";

const CSRF_COOKIE = "edurima_csrf";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/** Read a cookie value in the browser (null on the server or when missing). */
export function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

// Adds the CSRF header to every state-changing request.
const csrf: Middleware = {
  onRequest({ request }) {
    if (!SAFE_METHODS.has(request.method)) {
      const token = readCookie(CSRF_COOKIE);
      if (token) request.headers.set("X-CSRF-Token", token);
    }
    return request;
  },
};

/** The shared browser client. */
export const api = createClient<paths>({
  baseUrl: process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000",
  credentials: "include",
});
api.use(csrf);

/**
 * Run `call`; if it fails with 401 (access token expired), refresh the session
 * once and retry. Concurrent callers share one refresh request.
 */
let refreshing: Promise<boolean> | null = null;
export async function withRefresh<T extends { response: Response }>(
  call: () => Promise<T>,
): Promise<T> {
  const first = await call();
  if (first.response.status !== 401) return first;
  refreshing ??= api
    .POST("/auth/refresh")
    .then((r) => r.response.ok)
    .finally(() => {
      refreshing = null;
    });
  return (await refreshing) ? call() : first;
}
