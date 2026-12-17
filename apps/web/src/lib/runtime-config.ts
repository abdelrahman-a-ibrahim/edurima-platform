/**
 * Runtime configuration for the Next.js server (#58).
 *
 * These values are read from the environment when the server runs, never
 * inlined at build time (unlike `NEXT_PUBLIC_*` variables), so one image runs
 * in every environment: local, staging and production differ only in their
 * environment variables. The browser gets the API URL from the `data-api-url`
 * attribute the root layout puts on <html>.
 */

/** Public API origin, as the browser reaches it (e.g. https://api.edurima.com). */
export function publicApiUrl(): string {
  return process.env.PUBLIC_API_URL ?? "http://localhost:8000";
}

/** API origin for server-side calls: the in-cluster address when set. */
export function internalApiUrl(): string {
  return process.env.API_INTERNAL_URL ?? publicApiUrl();
}

/** Public site origin for the sitemap and robots.txt. */
export function siteUrl(): string {
  return process.env.SITE_URL ?? "https://www.edurima.com";
}

/** Self-hosted Jitsi host, allowed by the CSP and Permissions-Policy. */
export function jitsiDomain(): string {
  return process.env.JITSI_DOMAIN ?? "meet.edurima.com";
}
