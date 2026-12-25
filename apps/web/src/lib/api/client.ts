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

/**
 * API origin for this client. In the browser it comes from the `data-api-url`
 * attribute the root layout sets from the server's runtime environment, so
 * the same build works in every environment (#58). During server rendering
 * the environment is read directly.
 */
export function apiBaseUrl(): string {
  const fromPage =
    typeof document === "undefined" ? undefined : document.documentElement.dataset.apiUrl;
  return fromPage ?? process.env.PUBLIC_API_URL ?? "http://localhost:8000";
}

/** The shared browser client. */
export const api = createClient<paths>({
  baseUrl: apiBaseUrl(),
  credentials: "include",
});
api.use(csrf);

/*
 * Session renewal. The API rotates the refresh token on every use and treats
 * a reused (already rotated) token as theft, revoking the whole session. So
 * two refreshes must never race:
 * - inside a tab, concurrent callers share one in-flight request;
 * - across tabs, the Web Locks API runs one refresh at a time (each tab then
 *   uses the newest refresh cookie);
 * - a refresh that succeeded in the last few seconds is reused.
 */
let refreshing: Promise<boolean> | null = null;
let lastRefreshAt = 0;
const REUSE_MS = 10_000;

/** Run `fn` while holding a cross-tab lock (or directly where locks are missing). */
function withTabLock<T>(fn: () => Promise<T>): Promise<T> {
  if (typeof navigator !== "undefined" && navigator.locks) {
    return navigator.locks.request("edurima-session-refresh", fn) as Promise<T>;
  }
  return fn();
}

/** Renew the session once; resolves true if the access token was renewed. */
export function refreshSession(): Promise<boolean> {
  if (Date.now() - lastRefreshAt < REUSE_MS) return Promise.resolve(true);
  refreshing ??= withTabLock(() =>
    api
      .POST("/auth/refresh")
      .then((r) => r.response.ok)
      .catch(() => false),
  )
    .then((ok) => {
      if (ok) lastRefreshAt = Date.now();
      return ok;
    })
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

/**
 * Run `call`; if it fails with 401 (access token expired), refresh the session
 * once (shared, see above) and retry.
 */
export async function withRefresh<T extends { response: Response }>(
  call: () => Promise<T>,
): Promise<T> {
  const first = await call();
  if (first.response.status !== 401) return first;
  return (await refreshSession()) ? call() : first;
}
